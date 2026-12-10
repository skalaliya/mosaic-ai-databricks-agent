"""Deterministic offline model.

A small rule-based policy that behaves like a tool-calling chat model: it picks
tools from the user's intent, then writes an extractive answer from the tool
results with inline citations, and abstains when nothing relevant was found.
It exists so the whole graph, guardrails and evaluation gate run in CI without
credentials. It is not meant to be clever.
"""

from __future__ import annotations

import json
import math
import re
from typing import Any

from ..retrieval.text import tokenize
from .base import ModelTurn, ToolCall

SUBURBS = ("northbridge", "glenhaven", "riverside", "bayview")
ABSTAIN = (
    "I couldn't find that in Harbourline Water's policies, so I won't guess. You can call the customer team or lodge a service request."
)


def _last_user(messages: list[dict[str, Any]]) -> tuple[int, str]:
    for i in range(len(messages) - 1, -1, -1):
        if messages[i]["role"] == "user":
            return i, messages[i]["content"]
    return -1, ""


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\s+-\s+", text)
    return [s.strip().lstrip("- ").strip() for s in parts if len(s.strip()) > 20]


class LocalRuleModel:
    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> ModelTurn:
        idx, question = _last_user(messages)
        results = [m for m in messages[idx + 1 :] if m["role"] == "tool"]
        if not results:
            return ModelTurn(tool_calls=self._plan(question))
        # Map each search call to the query it ran, so multi-intent answers score the right sub-question.
        queries = {
            tc["id"]: json.loads(tc["function"]["arguments"]).get("query", question)
            for m in messages[idx + 1 :]
            for tc in m.get("tool_calls", [])
            if tc["function"]["name"] == "search_policies"
        }
        return ModelTurn(content=self._answer(question, results, queries))

    # -- planning -----------------------------------------------------------
    def _plan(self, q: str) -> list[ToolCall]:
        ql = q.lower()
        calls: list[tuple[str, dict[str, Any]]] = []
        suburb = next((s for s in SUBURBS if s in ql), None)
        kl = re.search(r"(\d+(?:\.\d+)?)\s*(?:kl|kilolitres?)", ql)
        asking_how = re.match(r"\s*(how|what|when|can|do|does|where)\b", ql) or re.search(r"\bhow (do|can) i\b", ql)
        if not asking_how and re.search(r"\b(lodge|report|raise)\b.*\b(leak|meter|request|discoloured|billing)\b", ql):
            category = next(
                (c for c, k in [("leak", "leak"), ("meter", "meter"), ("water_quality", "discolou"), ("billing", "bill")] if k in ql),
                "leak",
            )
            calls.append(("lodge_service_request", {"category": category, "description": q[:200]}))
        elif "my account" in ql or "my usage" in ql:
            calls.append(("get_my_account", {}))
        elif kl and re.search(r"\b(bill|cost|pay|estimate)\b", ql):
            ctype = "business" if re.search(r"\b(business|cafe|shop|commercial)\b", ql) else "residential"
            calls.append(
                (
                    "estimate_quarterly_bill",
                    {"customer_type": ctype, "usage_kl": float(kl.group(1)), "concession": bool(re.search(r"concession|pension", ql))},
                )
            )
        elif suburb and re.search(r"outage|no water|supply|restor|interrupt", ql):
            calls.append(("get_outage_status", {"suburb": suburb.title()}))
            # Multi-intent: live status plus a policy question in the same message.
            if re.search(r"rebate|compensat|notif|update|how long|entitle", ql):
                policy_part = re.split(r",?\s+and\s+", q, maxsplit=1)[-1]
                calls.append(("search_policies", {"query": policy_part}))
        else:
            calls.append(("search_policies", {"query": q}))
        return [ToolCall(id=f"call_{i}", name=n, arguments=a) for i, (n, a) in enumerate(calls)]

    # -- answering ----------------------------------------------------------
    def _answer(self, q: str, results: list[dict[str, Any]], queries: dict[str, str]) -> str:
        parts: list[str] = []
        for r in results:
            name, payload = r.get("name", ""), r["content"]
            if payload.startswith("ERROR:"):
                if "confirm" in payload:
                    parts.append("This will lodge a service request on your account. Reply 'I confirm' to go ahead.")
                else:
                    parts.append("Sorry, I couldn't complete that request.")
                continue
            data = json.loads(payload)
            if name == "search_policies":
                parts.append(self._extractive(queries.get(r.get("tool_call_id"), q), data))
            elif name == "get_outage_status":
                if not data:
                    parts.append("There are no current or planned outages recorded for that suburb.")
                for o in data:
                    parts.append(
                        f"{o['suburb']}: outage {o['outage_id']} is {o['status'].lower()} ({o['priority']}, {o['cause'].lower()}), "
                        f"estimated restoration {o['estimated_restoration']}. [source: table:outages]"
                    )
            elif name == "estimate_quarterly_bill":
                parts.append(
                    f"Estimated quarterly bill: ${data['total']:.2f} (water service ${data['water_service']:.2f}, "
                    f"concession -${data['concession_discount']:.2f}, wastewater ${data['wastewater_service']:.2f}, "
                    f"usage ${data['usage_charge']:.2f} for {data['usage_kl']:g} kL). [source: tariffs-2026#residential]"
                    if data["customer_type"] == "residential"
                    else f"Estimated quarterly bill: ${data['total']:.2f} (service ${data['water_service']:.2f}, usage ${data['usage_charge']:.2f} for {data['usage_kl']:g} kL). [source: tariffs-2026#business]"
                )
            elif name == "get_my_account":
                parts.append(
                    "I couldn't find an account linked to your sign-in."
                    if data is None
                    else f"Your account {data['account_id']} ({data['customer_type']}, {data['suburb']}) used {data['annual_usage_kl']} kL in the last 12 months."
                )
            elif name == "lodge_service_request":
                parts.append(f"Done. Your {data['category'].replace('_', ' ')} request is lodged with reference {data['reference']}.")
        return " ".join(p for p in parts if p) or ABSTAIN

    def _extractive(self, q: str, hits: list[dict[str, Any]]) -> str:
        qt = set(tokenize(q))
        sents = [(s, h["citation"], set(tokenize(s))) for h in hits for s in _sentences(h["text"])]
        if not sents or not qt:
            return ABSTAIN
        # IDF over the candidate sentences, so domain words like "water" count less.
        idf = {t: math.log(1 + len(sents) / (1 + sum(t in toks for _, _, toks in sents))) for t in qt}
        total = sum(idf.values())
        scored = sorted(
            ((sum(idf[t] for t in qt & toks) / total, s, c) for s, c, toks in sents if qt & toks),
            key=lambda x: -x[0],
        )
        if not scored or scored[0][0] < 0.25:
            return ABSTAIN
        top_score, _, top_cite = scored[0]
        same_doc = top_cite.split("#")[0]
        best = [x for x in scored[:2] if x[0] >= top_score * 0.9 or (x[0] >= top_score * 0.7 and x[2].split("#")[0] == same_doc)]
        return " ".join(f"{s.rstrip('.')}. [source: {c}]" for _, s, c in best)
