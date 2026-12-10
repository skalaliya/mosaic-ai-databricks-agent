import json
from pathlib import Path

from mosaic_agent.evaluation.harness import load_dataset, run_eval
from mosaic_agent.evaluation.scorers import abstention, citation_accuracy, fact_recall

THRESHOLDS = json.loads((Path(__file__).parents[1] / "src/mosaic_agent/evaluation/thresholds.json").read_text())


def test_scorers_on_handmade_rows():
    out = {"answer": "It costs $40. [source: a#b]", "citations": ["a#b"], "tool_calls": [], "blocked": False}
    assert fact_recall({}, out, {"expected_facts": ["$40", "$60"]}) == 0.5
    assert citation_accuracy({}, out, {"expected_docs": ["a"]}) == 1.0
    assert abstention({}, out, {"should_abstain": True}) == 0.0
    assert fact_recall({}, out, {}) is None


def test_dataset_ids_are_unique():
    ids = [r["id"] for r in load_dataset()]
    assert len(ids) == len(set(ids)) >= 20


def test_regression_gate(agent):
    report = run_eval(agent)
    ok, problems = report.passed(THRESHOLDS)
    assert ok, problems
