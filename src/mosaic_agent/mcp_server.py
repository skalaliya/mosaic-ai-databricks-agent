"""MCP server exposing the agent's governed tools.

Lets other agents (Claude, Copilot Studio, a Mosaic AI supervisor agent, an IDE)
use the same tools under the same controls: argument validation, write
confirmation and PII masking. Run with:

    python -m mosaic_agent.mcp_server          # stdio transport

On Databricks the equivalent is a managed MCP server over the UC functions
(``/api/2.0/mcp/functions/{catalog}/{schema}``) or this file deployed as a
Databricks App.
"""

from __future__ import annotations

import json
import os
from typing import Any

from mcp.server.fastmcp import FastMCP

from .agent import CustomerAgent
from .guardrails import redact_pii
from .tools import ToolContext, ToolError

mcp = FastMCP("harbourline-customer-tools")
_agent = CustomerAgent()


def _ctx(confirm: bool = False) -> ToolContext:
    return ToolContext(user=os.getenv("MCP_USER", "anonymous"), confirmed_write=confirm, retriever=_agent.retriever)


def _call(name: str, args: dict[str, Any], confirm: bool = False) -> str:
    try:
        result = _agent.registry.call(name, args, _ctx(confirm))
    except (ToolError, ValueError) as exc:
        return f"ERROR: {exc}"
    return redact_pii(json.dumps(result))[0]


@mcp.tool()
def search_policies(query: str) -> str:
    """Hybrid search over Harbourline Water policies; returns cited passages."""
    return _call("search_policies", {"query": query})


@mcp.tool()
def get_outage_status(suburb: str) -> str:
    """Current and planned outages for a suburb."""
    return _call("get_outage_status", {"suburb": suburb})


@mcp.tool()
def estimate_quarterly_bill(customer_type: str, usage_kl: float, concession: bool = False) -> str:
    """Estimate a quarterly bill (customer_type: residential or business)."""
    return _call("estimate_quarterly_bill", {"customer_type": customer_type, "usage_kl": usage_kl, "concession": concession})


@mcp.tool()
def ask_agent(question: str) -> str:
    """Ask the full agent (guardrails, tools and citations included)."""
    return _agent.ask(question, user=os.getenv("MCP_USER", "anonymous")).answer


if __name__ == "__main__":
    mcp.run()
