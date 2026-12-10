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

`multi-intent-outage-and-rebate` scores 0.5 on fact recall with the offline
stand-in model. It finds the live outage but can't connect "lasts all day" to
the policy's "more than 5 hours", so it abstains on the rebate half. The row is
kept on purpose because it is the reasoning gap a real model should close, and
the release job measures that with the Groundedness and Correctness judges.

## Fixed

`pii-in-prompt` used to fail citation accuracy: after an email and phone number
were masked, the words "email" and "phone" pulled the privacy policy above the
service-request policy. `strip_redacted_clauses` now drops the clauses that
held masked PII before the text is used as a search query.
