# ADR 0001: Agent Bricks vs a code-first custom agent

**Status:** accepted · **Context:** customer assistant over policy docs plus live account and outage data.

## Options

| | Agent Bricks (Knowledge Assistant, Multi-Agent Supervisor) | Code-first (LangGraph + Agent Framework) |
|---|---|---|
| Time to first demo | Hours. Point at a volume or index, get an endpoint and auto-optimisation. | Days. |
| Control over flow | Limited to what the brick exposes. | Full: explicit guard nodes, tool policies, routing. |
| Custom tool rules (write confirmation, per-conversation caps) | Hard to express. | Natural. |
| Evaluation | Built-in quality loop, MLflow judges. | MLflow 3 judges + our own code scorers in CI. |
| Portability | Databricks only. | Graph runs locally and in CI; serving is Databricks. |

## Decision

Code-first with LangGraph, wrapped as an MLflow `ResponsesAgent` and deployed
with `agents.deploy`. The requirement that decides it is the tool-misuse
control: write tools must be confirmed by the user and capped, and every
answer's citations must be checked against what was actually retrieved. Both
are graph-level rules.

## When to pick Agent Bricks instead

- Pure document Q&A with no write tools: start with **Knowledge Assistant** and
  compare it against this agent on the same evaluation set before building.
- Field extraction from documents (meter dispute letters, invoices):
  **Information Extraction** / **Document Intelligence**.
- Routing between several agents and Genie spaces: **Multi-Agent Supervisor**
  with this agent and the outages Genie space as sub-agents.

Either way, the evaluation set and scorers in `src/mosaic_agent/evaluation`
are the contract, so the choice can be revisited with data.
