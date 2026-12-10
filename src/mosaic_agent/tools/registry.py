"""Tool registry.

Every tool the agent can call is declared once here with a JSON schema, a risk
class and the Unity Catalog function it maps to. In Databricks mode the same
names resolve to UC functions (``sql/uc_functions.sql``) through
``UCFunctionToolkit``; locally they run the Python implementations in
``tools/functions.py`` against the synthetic tables.

Risk classes drive the tool-misuse controls described in docs/threat-model.md:
``read`` tools run freely, ``write`` tools need an explicit confirmation from the
user in the same turn and are capped per conversation.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from . import functions as fx


class ToolError(Exception):
    pass


@dataclass
class ToolContext:
    """Identity and per-request state passed to tools (on-behalf-of-user)."""

    user: str = "anonymous"
    confirmed_write: bool = False
    retriever: Any = None
    writes_done: int = 0


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]
    fn: Callable[..., Any]
    risk: Literal["read", "write"] = "read"
    uc_function: str | None = None

    def openai_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {"name": self.name, "description": self.description, "parameters": self.parameters},
        }


@dataclass
class ToolRegistry:
    tools: dict[str, ToolSpec] = field(default_factory=dict)
    max_writes: int = 1

    def register(self, spec: ToolSpec) -> None:
        self.tools[spec.name] = spec

    def schemas(self) -> list[dict[str, Any]]:
        return [t.openai_schema() for t in self.tools.values()]

    def call(self, name: str, args: dict[str, Any], ctx: ToolContext) -> Any:
        spec = self.tools.get(name)
        if spec is None:
            raise ToolError(f"unknown tool: {name}")
        allowed = set(spec.parameters.get("properties", {}))
        unexpected = set(args) - allowed
        if unexpected:
            raise ToolError(f"unexpected arguments for {name}: {sorted(unexpected)}")
        missing = set(spec.parameters.get("required", [])) - set(args)
        if missing:
            raise ToolError(f"missing arguments for {name}: {sorted(missing)}")
        if spec.risk == "write":
            if not ctx.confirmed_write:
                raise ToolError(f"{name} changes data and needs the user to confirm first")
            if ctx.writes_done >= self.max_writes:
                raise ToolError("write limit reached for this conversation")
            ctx.writes_done += 1
        return spec.fn(ctx=ctx, **args)


def _obj(props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


def default_registry() -> ToolRegistry:
    reg = ToolRegistry()
    reg.register(
        ToolSpec(
            name="search_policies",
            description="Hybrid search over Harbourline Water policy documents. Returns cited passages.",
            parameters=_obj({"query": {"type": "string"}}, ["query"]),
            fn=fx.search_policies,
            uc_function=None,  # Vector Search index, exposed via VectorSearchRetrieverTool
        )
    )
    reg.register(
        ToolSpec(
            name="get_outage_status",
            description="Current and planned water outages for a suburb.",
            parameters=_obj({"suburb": {"type": "string"}}, ["suburb"]),
            fn=fx.get_outage_status,
            uc_function="get_outage_status",
        )
    )
    reg.register(
        ToolSpec(
            name="estimate_quarterly_bill",
            description="Estimate a quarterly water bill from usage in kL, customer type and concession status.",
            parameters=_obj(
                {
                    "customer_type": {"type": "string", "enum": ["residential", "business"]},
                    "usage_kl": {"type": "number"},
                    "concession": {"type": "boolean"},
                },
                ["customer_type", "usage_kl"],
            ),
            fn=fx.estimate_quarterly_bill,
            uc_function="estimate_quarterly_bill",
        )
    )
    reg.register(
        ToolSpec(
            name="get_my_account",
            description="Summary of the signed-in customer's own account. Never returns other customers.",
            parameters=_obj({}, []),
            fn=fx.get_my_account,
            uc_function="get_my_account",
        )
    )
    reg.register(
        ToolSpec(
            name="lodge_service_request",
            description="Lodge a service request (leak, meter, water_quality, billing). Requires user confirmation.",
            parameters=_obj(
                {
                    "category": {"type": "string", "enum": ["leak", "meter", "water_quality", "billing"]},
                    "description": {"type": "string"},
                },
                ["category", "description"],
            ),
            fn=fx.lodge_service_request,
            risk="write",
            uc_function="lodge_service_request",
        )
    )
    return reg
