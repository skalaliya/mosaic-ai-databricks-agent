"""Local stand-in for Mosaic AI Gateway policies.

``GatewayPolicy`` applies the same per-user rate limit and token budget that
``resources/serving.yml`` configures on the serving endpoint, and
``UsageLogger`` writes records shaped like AI Gateway inference-table rows, so
dashboards and evaluation jobs can be developed against local runs.
"""

from __future__ import annotations

import json
import time
import uuid
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class RateLimitExceeded(Exception):
    pass


@dataclass
class GatewayPolicy:
    calls_per_minute: int = 20
    tokens_per_request: int = 4000
    _calls: dict[str, deque[float]] = field(default_factory=lambda: defaultdict(deque))

    def check(self, user: str, prompt_tokens: int, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        window = self._calls[user]
        while window and now - window[0] > 60:
            window.popleft()
        if len(window) >= self.calls_per_minute:
            raise RateLimitExceeded(f"rate limit of {self.calls_per_minute}/min reached for {user}")
        if prompt_tokens > self.tokens_per_request:
            raise RateLimitExceeded(f"request of ~{prompt_tokens} tokens exceeds budget {self.tokens_per_request}")
        window.append(now)


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


@dataclass
class UsageLogger:
    path: Path | None = None
    records: list[dict[str, Any]] = field(default_factory=list)

    def log(
        self, *, user: str, request: str, response: str, status: str, tool_calls: list[str], guardrails: list[str], latency_ms: float
    ) -> dict[str, Any]:
        rec = {
            "databricks_request_id": str(uuid.uuid4()),
            "timestamp_ms": int(time.time() * 1000),
            "requester": user,
            "status_code": 200 if status == "ok" else 400,
            "status": status,
            "request": request,
            "response": response,
            "tool_calls": tool_calls,
            "guardrails_triggered": guardrails,
            "usage": {"prompt_tokens": estimate_tokens(request), "completion_tokens": estimate_tokens(response)},
            "execution_time_ms": round(latency_ms, 1),
        }
        self.records.append(rec)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
        return rec
