"""Runtime settings.

``MOSAIC_AGENT_MODE=local`` (default) runs fully offline with a deterministic
model and an in-memory hybrid index. ``MOSAIC_AGENT_MODE=databricks`` swaps in
Model Serving (through Mosaic AI Gateway), Vector Search and Unity Catalog
functions. Everything else (graph, guardrails, evaluation) is shared.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"


@dataclass(frozen=True)
class Settings:
    mode: str = field(default_factory=lambda: os.getenv("MOSAIC_AGENT_MODE", "local"))
    catalog: str = field(default_factory=lambda: os.getenv("UC_CATALOG", "harbourline"))
    schema: str = field(default_factory=lambda: os.getenv("UC_SCHEMA", "customer_ai"))
    llm_endpoint: str = field(default_factory=lambda: os.getenv("LLM_ENDPOINT", "databricks-claude-sonnet-4"))
    vs_endpoint: str = field(default_factory=lambda: os.getenv("VS_ENDPOINT", "vs-customer-ai"))
    top_k: int = 4
    rerank_k: int = 3
    max_tool_calls: int = 3
    max_output_tokens: int = 600

    @property
    def vs_index(self) -> str:
        return f"{self.catalog}.{self.schema}.policy_chunks_index"

    def uc_function(self, name: str) -> str:
        return f"{self.catalog}.{self.schema}.{name}"


def get_settings() -> Settings:
    return Settings()
