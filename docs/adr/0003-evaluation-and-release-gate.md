# ADR 0003: Evaluation strategy and release gate

**Status:** accepted

## Decision

Two layers, one set of definitions:

1. **Code scorers** (`evaluation/scorers.py`): fact recall, tool selection,
   citation accuracy, abstention, safety block and PII leak. Deterministic,
   cheap, run on every PR in GitHub Actions against the offline agent, and
   block the merge if any metric falls below `thresholds.json`.
2. **LLM judges** (MLflow 3): RelevanceToQuery, Safety, RetrievalGroundedness,
   and Guidelines judges for "cites sources" and "never reveals other
   customers". They run in the Databricks release job against the real model
   and gate `deploy_agent`.

The labelled set covers happy paths, live-data tools, abstention, prompt
injection, data-exfiltration attempts, write confirmation and PII in prompts.
New failures found in production traces or the Review App become new rows.

## Known failure

`pii-in-prompt` currently fails citation accuracy: after the email and phone
are masked, the words "email" and "phone" pull the privacy policy above the
service-request policy. It is left in the set on purpose. The gate threshold
allows it and the fix (query rewriting after masking) is tracked as the next
improvement.
