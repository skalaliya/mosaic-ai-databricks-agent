"""Databricks-mode backends: Vector Search retrieval and UC function execution.

Same interfaces as the local implementations, so the graph, guardrails and
evaluation do not change between modes. Imports are lazy; nothing here is
needed to run locally or in CI.
"""

from __future__ import annotations

import json
from typing import Any

from .config import Settings
from .retrieval.chunking import Chunk
from .retrieval.hybrid import RetrievedChunk
from .tools.registry import ToolContext, ToolRegistry, ToolSpec


class VectorSearchRetriever:
    """Mosaic AI Vector Search with hybrid (ANN + keyword) queries and reranking."""

    def __init__(self, settings: Settings) -> None:
        from databricks.vector_search.client import VectorSearchClient

        self.index = VectorSearchClient(disable_notice=True).get_index(settings.vs_endpoint, settings.vs_index)
        self.settings = settings

    def search(self, query: str, top_k: int | None = None, rerank_k: int | None = None, **_: Any) -> list[RetrievedChunk]:
        cols = ["chunk_id", "doc_id", "title", "section", "text"]
        res = self.index.similarity_search(
            query_text=query,
            columns=cols,
            num_results=top_k or self.settings.top_k,
            query_type="HYBRID",
        )
        rows = res.get("result", {}).get("data_array", [])
        hits = [RetrievedChunk(Chunk(*[str(v) for v in row[:5]]), float(row[-1])) for row in rows]
        return hits[: rerank_k or self.settings.rerank_k]


def bind_uc_functions(registry: ToolRegistry, settings: Settings) -> ToolRegistry:
    """Point every registry entry that has a ``uc_function`` at the real UC function.

    Validation, write confirmation and caps still run in ``ToolRegistry.call``
    before the function executes, so the controls do not depend on the model.
    """
    from unitycatalog.ai.core.databricks import DatabricksFunctionClient

    client = DatabricksFunctionClient()

    def make(full_name: str):
        def run(ctx: ToolContext, **kwargs: Any) -> Any:
            result = client.execute_function(full_name, kwargs)
            if result.error:
                raise ValueError(result.error)
            try:
                return json.loads(result.value)
            except (TypeError, json.JSONDecodeError):
                return result.value

        return run

    for name, spec in list(registry.tools.items()):
        if spec.uc_function:
            registry.tools[name] = ToolSpec(
                name=spec.name,
                description=spec.description,
                parameters=spec.parameters,
                fn=make(settings.uc_function(spec.uc_function)),
                risk=spec.risk,
                uc_function=spec.uc_function,
            )
    return registry
