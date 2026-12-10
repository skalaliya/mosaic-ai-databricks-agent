"""Model Serving client (Databricks mode).

Calls a Foundation Model API or external-model endpoint (for example Azure
OpenAI registered as an external model) through its OpenAI-compatible
interface. The endpoint sits behind Mosaic AI Gateway, which applies rate
limits, PII/safety guardrails, usage tracking and inference tables; see
resources/serving.yml.
"""

from __future__ import annotations

import json
from typing import Any

from ..config import get_settings
from .base import ModelTurn, ToolCall


class DatabricksServingModel:
    def __init__(self, endpoint: str | None = None, temperature: float = 0.0) -> None:
        from databricks.sdk import WorkspaceClient  # imported lazily: optional dependency

        self.endpoint = endpoint or get_settings().llm_endpoint
        self.temperature = temperature
        self.client = WorkspaceClient().serving_endpoints.get_open_ai_client()

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ModelTurn:
        resp = self.client.chat.completions.create(
            model=self.endpoint,
            messages=messages,
            tools=tools or None,
            temperature=self.temperature,
            max_tokens=get_settings().max_output_tokens,
        )
        msg = resp.choices[0].message
        calls = [
            ToolCall(id=tc.id, name=tc.function.name, arguments=json.loads(tc.function.arguments or "{}")) for tc in (msg.tool_calls or [])
        ]
        return ModelTurn(content=msg.content, tool_calls=calls)
