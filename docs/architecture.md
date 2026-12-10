# Architecture

```mermaid
flowchart LR
    subgraph Users
        C[Customer<br/>Databricks App / web chat]
        A[Analyst]
        X[Other agents<br/>Copilot Studio, IDEs]
    end

    subgraph Azure["Azure (Australia East, Private Link)"]
        Entra[Entra ID<br/>SCIM groups]
        KV[Key Vault<br/>secret scope]
        AOAI[Azure OpenAI<br/>private endpoint]
    end

    subgraph DBX["Azure Databricks workspace"]
        App[Databricks App<br/>on-behalf-of-user]
        EP[Agent endpoint<br/>Mosaic AI Agent Framework]
        subgraph Graph["LangGraph agent (ResponsesAgent)"]
            IG[input guard<br/>PII mask, injection screen] --> LLM[tool-calling LLM]
            LLM <--> T[tools node<br/>arg validation, write confirm]
            LLM --> OG[output guard<br/>citation check, PII mask]
        end
        GW[Mosaic AI Gateway<br/>rate limits, guardrails,<br/>usage + inference tables]
        FM[Model Serving<br/>Foundation Model APIs /<br/>external model]
        VS[Vector Search<br/>hybrid + rerank]
        UC[Unity Catalog<br/>functions, tables, grants,<br/>column masks]
        MCP[MCP server<br/>UC functions as tools]
        G[Genie space<br/>outages analytics]
        ML[MLflow 3<br/>tracing, eval, judges,<br/>monitoring, Review App]
    end

    C --> App --> EP --> IG
    X --> MCP --> UC
    A --> G --> UC
    LLM --> GW --> FM
    FM -. external model .-> AOAI
    GW -. key .-> KV
    T --> VS
    T --> UC
    EP --> ML
    Entra --> UC
```

## Request path

1. The App forwards the signed-in user's token, so the agent endpoint and every
   UC function it calls run as that user (on-behalf-of-user auth).
2. `input_guard` masks PII and screens for direct prompt injection. Flagged
   requests are refused before any model call, which also saves tokens.
3. The model chooses tools. `search_policies` runs a hybrid query on Vector
   Search; the rest are Unity Catalog functions. The registry rejects unknown
   tools and arguments, and write tools need an explicit confirmation in the
   same turn and are capped per conversation.
4. Retrieved passages are screened for indirect injection and dropped if
   flagged. The model answers only from tool output, citing `[source: doc#section]`.
5. `output_guard` removes any citation the tools never returned, then masks PII.
6. AI Gateway applies endpoint-level rate limits and PII/safety guardrails,
   and logs usage and payloads to inference tables in Unity Catalog.

## Local vs Databricks

| Concern | Local / CI | Databricks |
|---|---|---|
| Chat model | `LocalRuleModel` (deterministic) | Model Serving via AI Gateway (`DatabricksServingModel`) |
| Retrieval | in-memory BM25 + hashing embeddings, RRF, rerank | Vector Search `query_type="HYBRID"` (`VectorSearchRetriever`) |
| Tools | Python in `tools/functions.py` on CSVs | UC functions in `sql/uc_functions.sql` |
| Tracing | no-op or local MLflow | MLflow tracing to the experiment and inference tables |
| Evaluation | `harness.py` gate + `mlflow.genai.evaluate` | same scorers + LLM judges, job gate before deploy |

The graph, guardrails, registry and scorers are the same code in both modes.

## Delivery

`databricks.yml` defines dev, test and prod targets. GitHub Actions runs lint,
unit tests and the offline evaluation gate on every PR. On merge, the deploy
workflow authenticates with GitHub OIDC and runs the `agent_release` job:
build index and tools → log and register the agent in UC → MLflow evaluation
with LLM judges → deploy only if the gate passes. Prod needs an environment
approval.
