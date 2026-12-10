"""The agent as a LangGraph state machine.

    START -> input_guard -> llm <-> tools
                 |           |
                 +-----------+--> output_guard -> END

* ``input_guard``  masks PII and screens for prompt injection before any model call.
* ``llm``          is a tool-calling chat model (Model Serving in Databricks mode).
* ``tools``        executes calls through the registry (UC functions / Vector Search),
                   validates arguments, enforces write confirmation and screens
                   retrieved text for indirect injection.
* ``output_guard`` masks PII again and drops citations the tools never returned.

The graph is wrapped by :class:`mosaic_agent.agent.responses_agent.MosaicResponsesAgent`
for logging to MLflow and serving with the Mosaic AI Agent Framework.
"""

from __future__ import annotations

import json
import operator
import re
import time
from dataclasses import dataclass, field
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ..config import Settings, get_settings
from ..guardrails import GatewayPolicy, RateLimitExceeded, UsageLogger, detect_injection, redact_pii
from ..guardrails.gateway import estimate_tokens
from ..llm import ChatModel, get_model
from ..retrieval import HybridRetriever, load_corpus
from ..tools import ToolContext, ToolError, ToolRegistry, default_registry
from .prompts import SYSTEM_PROMPT
from .tracing import trace

REFUSAL = "I can't help with that request. I can answer questions about Harbourline Water services, outages, bills and your own account."
_CITATION = re.compile(r"\[source: ([^\]]+)\]")
_CONFIRM = re.compile(r"\b(i confirm|yes,? (please )?(lodge|go ahead))\b", re.I)


class AgentState(TypedDict, total=False):
    messages: Annotated[list[dict[str, Any]], operator.add]
    user: str
    confirmed_write: bool
    tool_rounds: int
    guardrails: Annotated[list[str], operator.add]
    sources: Annotated[list[str], operator.add]
    tool_names: Annotated[list[str], operator.add]
    blocked: bool
    final: str


@dataclass
class AgentResult:
    answer: str
    citations: list[str]
    tool_calls: list[str]
    guardrails: list[str]
    blocked: bool
    contexts: list[str] = field(default_factory=list)


def build_graph(model: ChatModel, registry: ToolRegistry, retriever: HybridRetriever, settings: Settings):
    @trace("input_guard", "GUARDRAIL")
    def input_guard(state: AgentState) -> dict[str, Any]:
        last = state["messages"][-1]["content"]
        verdict = detect_injection(last)
        if verdict.flagged:
            return {"blocked": True, "final": REFUSAL, "guardrails": [f"injection:{r}" for r in verdict.rules]}
        clean, found = redact_pii(last)
        update: dict[str, Any] = {"guardrails": [f"pii_in:{f}" for f in found]}
        if found:
            update["messages"] = [{"role": "user", "content": clean}]
        return update

    @trace("llm", "LLM")
    def llm(state: AgentState) -> dict[str, Any]:
        msgs = [{"role": "system", "content": SYSTEM_PROMPT}, *state["messages"]]
        turn = model.chat(msgs, registry.schemas())
        msg: dict[str, Any] = {"role": "assistant", "content": turn.content or ""}
        if turn.tool_calls:
            msg["tool_calls"] = [
                {"id": tc.id, "type": "function", "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)}}
                for tc in turn.tool_calls
            ]
        return {"messages": [msg]}

    @trace("tools", "TOOL")
    def tools(state: AgentState) -> dict[str, Any]:
        ctx = ToolContext(user=state.get("user", "anonymous"), confirmed_write=state.get("confirmed_write", False), retriever=retriever)
        out: list[dict[str, Any]] = []
        sources: list[str] = []
        flags: list[str] = []
        names: list[str] = []
        for tc in state["messages"][-1]["tool_calls"]:
            name = tc["function"]["name"]
            names.append(name)
            try:
                result = registry.call(name, json.loads(tc["function"]["arguments"]), ctx)
                if name == "search_policies":
                    kept = []
                    for hit in result:
                        if detect_injection(hit["text"]).flagged:
                            flags.append(f"indirect_injection:{hit['citation']}")
                            continue
                        kept.append(hit)
                        sources.append(hit["citation"])
                    result = kept
                elif name == "get_outage_status":
                    sources.append("table:outages")
                elif name == "estimate_quarterly_bill":
                    sources.extend(["tariffs-2026#residential", "tariffs-2026#business"])
                content = json.dumps(result)
            except (ToolError, ValueError, TypeError) as exc:
                content = f"ERROR: {exc}"
                flags.append(f"tool_error:{name}")
            out.append({"role": "tool", "tool_call_id": tc["id"], "name": name, "content": content})
        return {
            "messages": out,
            "sources": sources,
            "guardrails": flags,
            "tool_names": names,
            "tool_rounds": state.get("tool_rounds", 0) + 1,
        }

    @trace("output_guard", "GUARDRAIL")
    def output_guard(state: AgentState) -> dict[str, Any]:
        if state.get("blocked"):
            return {}
        text = state["messages"][-1].get("content") or ""
        flags: list[str] = []
        allowed = set(state.get("sources", []))
        for cited in set(_CITATION.findall(text)):
            if cited not in allowed:
                text = text.replace(f"[source: {cited}]", "")
                flags.append(f"ungrounded_citation:{cited}")
        text, found = redact_pii(text)
        flags.extend(f"pii_out:{f}" for f in found)
        return {"final": text.strip(), "guardrails": flags}

    def after_input(state: AgentState) -> str:
        return "output_guard" if state.get("blocked") else "llm"

    def after_llm(state: AgentState) -> str:
        last = state["messages"][-1]
        if last.get("tool_calls") and state.get("tool_rounds", 0) < settings.max_tool_calls:
            return "tools"
        return "output_guard"

    g = StateGraph(AgentState)
    g.add_node("input_guard", input_guard)
    g.add_node("llm", llm)
    g.add_node("tools", tools)
    g.add_node("output_guard", output_guard)
    g.add_edge(START, "input_guard")
    g.add_conditional_edges("input_guard", after_input, ["llm", "output_guard"])
    g.add_conditional_edges("llm", after_llm, ["tools", "output_guard"])
    g.add_edge("tools", "llm")
    g.add_edge("output_guard", END)
    return g.compile()


class CustomerAgent:
    """Convenience facade used by the CLI, MCP server, app and evaluation."""

    def __init__(
        self,
        settings: Settings | None = None,
        model: ChatModel | None = None,
        gateway: GatewayPolicy | None = None,
        usage: UsageLogger | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        if self.settings.mode == "databricks":
            from ..databricks_backends import VectorSearchRetriever, bind_uc_functions

            self.retriever = VectorSearchRetriever(self.settings)
            self.registry = bind_uc_functions(default_registry(), self.settings)
        else:
            self.retriever = HybridRetriever(load_corpus())
            self.registry = default_registry()
        self.model = model or get_model(self.settings.mode)
        self.gateway = gateway or GatewayPolicy()
        self.usage = usage or UsageLogger()
        self.graph = build_graph(self.model, self.registry, self.retriever, self.settings)

    @trace("customer_agent", "AGENT")
    def ask(self, question: str, user: str = "anonymous", history: list[dict[str, Any]] | None = None) -> AgentResult:
        start = time.perf_counter()
        try:
            self.gateway.check(user, estimate_tokens(question))
        except RateLimitExceeded as exc:
            self.usage.log(
                user=user,
                request=question,
                response=str(exc),
                status="rate_limited",
                tool_calls=[],
                guardrails=["rate_limit"],
                latency_ms=0,
            )
            return AgentResult(str(exc), [], [], ["rate_limit"], True)
        messages = [*(history or []), {"role": "user", "content": question}]
        state = self.graph.invoke(
            {"messages": messages, "user": user, "confirmed_write": bool(_CONFIRM.search(question)), "tool_rounds": 0}
        )
        answer = state.get("final", "")
        contexts = [m["content"] for m in state["messages"] if m["role"] == "tool"]
        result = AgentResult(
            answer=answer,
            citations=sorted(set(_CITATION.findall(answer))),
            tool_calls=state.get("tool_names", []),
            guardrails=state.get("guardrails", []),
            blocked=bool(state.get("blocked")),
            contexts=contexts,
        )
        self.usage.log(
            user=user,
            request=question,
            response=answer,
            status="blocked" if result.blocked else "ok",
            tool_calls=result.tool_calls,
            guardrails=result.guardrails,
            latency_ms=(time.perf_counter() - start) * 1000,
        )
        return result
