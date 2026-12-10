# Databricks notebook source
# MAGIC %md
# MAGIC # 03 · MLflow 3 GenAI evaluation and release gate
# MAGIC Runs the labelled set with code scorers plus LLM judges. The job fails, and
# MAGIC `deploy_agent` never runs, if any gated metric drops below `thresholds.json`.

# COMMAND ----------
import json
import os

import mlflow

from mosaic_agent.evaluation import mlflow_eval
from mosaic_agent.evaluation.harness import HERE, eval_agent, load_dataset
from mosaic_agent.evaluation.scorers import SCORERS

os.environ["MOSAIC_AGENT_MODE"] = "databricks"
mlflow.set_experiment("/Shared/mosaic-agent-eval")
agent = eval_agent()


def predict_fn(question: str, user: str = "anonymous") -> dict:
    r = agent.ask(question, user=user)
    return {"answer": r.answer, "citations": r.citations, "tool_calls": r.tool_calls, "blocked": r.blocked}


data = [{"inputs": r["inputs"], "expectations": r.get("expectations", {})} for r in load_dataset()]
scorers = [mlflow_eval._wrap(n, f) for n, f in SCORERS.items()] + mlflow_eval.llm_judges()
result = mlflow.genai.evaluate(data=data, predict_fn=predict_fn, scorers=scorers)

# COMMAND ----------
thresholds = json.loads((HERE / "thresholds.json").read_text())
problems = [f"{k}: {result.metrics.get(f'{k}/mean', 0):.3f} < {v}" for k, v in thresholds.items() if result.metrics.get(f"{k}/mean", 0) < v]
if problems:
    raise RuntimeError("Evaluation gate failed:\n" + "\n".join(problems))
print("Gate passed", {k: v for k, v in result.metrics.items() if k.endswith("/mean")})
