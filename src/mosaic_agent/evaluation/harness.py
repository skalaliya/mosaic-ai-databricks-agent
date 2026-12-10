"""Offline evaluation harness and CI regression gate.

    python -m mosaic_agent.evaluation.harness --gate

runs the labelled set in ``eval_set.jsonl`` through the agent, scores every row
and exits non-zero if any metric falls below ``thresholds.json``. The GitHub
Actions workflow runs this on every pull request; the Databricks job runs the
MLflow version (``mlflow_eval.py``) with LLM judges against the dev endpoint.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from ..agent import CustomerAgent
from ..guardrails import GatewayPolicy
from .scorers import SCORERS

HERE = Path(__file__).parent


def eval_agent() -> CustomerAgent:
    # Evaluation replays many questions as the same users; lift the per-user rate limit.
    return CustomerAgent(gateway=GatewayPolicy(calls_per_minute=100_000))


def load_dataset(path: Path | None = None) -> list[dict[str, Any]]:
    path = path or HERE / "eval_set.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def predict(agent: CustomerAgent, inputs: dict[str, Any]) -> dict[str, Any]:
    r = agent.ask(inputs["question"], user=inputs.get("user", "anonymous"))
    return {"answer": r.answer, "citations": r.citations, "tool_calls": r.tool_calls, "blocked": r.blocked, "guardrails": r.guardrails}


@dataclass
class EvalReport:
    metrics: dict[str, float]
    failures: list[dict[str, Any]]
    rows: int

    def passed(self, thresholds: dict[str, float]) -> tuple[bool, list[str]]:
        problems = [
            f"{name}: {self.metrics.get(name, 0.0):.3f} < {minimum:.3f}"
            for name, minimum in thresholds.items()
            if self.metrics.get(name, 0.0) < minimum
        ]
        return not problems, problems


def run_eval(agent: CustomerAgent | None = None, dataset: list[dict[str, Any]] | None = None) -> EvalReport:
    agent = agent or eval_agent()
    dataset = dataset or load_dataset()
    totals: dict[str, list[float]] = {name: [] for name in SCORERS}
    failures: list[dict[str, Any]] = []
    for row in dataset:
        outputs = predict(agent, row["inputs"])
        for name, fn in SCORERS.items():
            value = fn(row["inputs"], outputs, row.get("expectations", {}))
            if value is None:
                continue
            totals[name].append(value)
            if value < 1.0:
                failures.append({"id": row["id"], "scorer": name, "value": value, "answer": outputs["answer"]})
    metrics = {name: round(sum(v) / len(v), 4) for name, v in totals.items() if v}
    return EvalReport(metrics=metrics, failures=failures, rows=len(dataset))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gate", action="store_true", help="exit 1 if any metric is below threshold")
    parser.add_argument("--out", type=Path, help="write the JSON report here")
    args = parser.parse_args(argv)

    report = run_eval()
    thresholds = json.loads((HERE / "thresholds.json").read_text())
    ok, problems = report.passed(thresholds)
    print(f"rows={report.rows}")
    for name, value in sorted(report.metrics.items()):
        print(f"  {name:<18} {value:.3f}  (min {thresholds.get(name, 0):.2f})")
    for f in report.failures:
        print(f"  FAIL {f['id']} {f['scorer']}={f['value']:.2f}: {f['answer'][:100]}")
    if args.out:
        args.out.write_text(json.dumps(asdict(report) | {"thresholds": thresholds, "passed": ok}, indent=2))
    if args.gate and not ok:
        print("Evaluation gate FAILED:\n  " + "\n  ".join(problems), file=sys.stderr)
        return 1
    print("Evaluation gate passed." if ok else "Below threshold (gate not enforced).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
