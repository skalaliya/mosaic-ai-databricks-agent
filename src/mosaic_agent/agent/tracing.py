"""MLflow tracing when available, a no-op otherwise.

On Databricks every node shows up as a span in the MLflow trace UI and in the
production monitoring tables. Locally (or in CI without mlflow) the decorator
is a passthrough so tracing never becomes a hard dependency.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar

F = TypeVar("F", bound=Callable[..., Any])

try:  # pragma: no cover - exercised only when mlflow is installed
    import mlflow

    def trace(name: str, span_type: str = "CHAIN") -> Callable[[F], F]:
        return mlflow.trace(name=name, span_type=span_type)  # type: ignore[return-value]

except ImportError:  # pragma: no cover

    def trace(name: str, span_type: str = "CHAIN") -> Callable[[F], F]:
        def deco(fn: F) -> F:
            return fn

        return deco
