"""Local implementations of the Unity Catalog functions in sql/uc_functions.sql.

They read the synthetic CSV tables in ``data/tables``. Keep the logic in step
with the SQL/Python UC definitions; tests/test_tools.py pins the behaviour.
"""

from __future__ import annotations

import csv
import hashlib
from functools import cache
from typing import TYPE_CHECKING, Any

from ..config import DATA_DIR
from ..guardrails.pii import strip_redacted_clauses

if TYPE_CHECKING:
    from .registry import ToolContext

# FY2026 tariffs, see data/docs/tariffs-2026.md
TARIFF = {
    "residential": {"service": 78.40, "wastewater": 152.10, "tier1": 2.61, "tier2": 3.12, "tier1_kl_qtr": 75.0},
    "business": {"service": 96.00, "wastewater": 0.0, "tier1": 2.61, "tier2": 2.61, "tier1_kl_qtr": float("inf")},
}
CONCESSION_CAP_QTR = 40.0  # $160 per year


@cache
def _table(name: str) -> tuple[dict[str, str], ...]:
    with (DATA_DIR / "tables" / f"{name}.csv").open(newline="", encoding="utf-8") as f:
        return tuple(csv.DictReader(f))


def search_policies(ctx: ToolContext, query: str) -> list[dict[str, Any]]:
    hits = ctx.retriever.search(strip_redacted_clauses(query))
    return [
        {"citation": h.chunk.citation, "title": h.chunk.title, "section": h.chunk.section, "text": h.chunk.text, "score": h.score}
        for h in hits
    ]


def get_outage_status(ctx: ToolContext, suburb: str) -> list[dict[str, str]]:
    rows = [r for r in _table("outages") if r["suburb"].lower() == suburb.strip().lower()]
    keep = ("outage_id", "suburb", "status", "priority", "estimated_restoration", "cause")
    return [{k: r[k] for k in keep} for r in rows]


def estimate_quarterly_bill(ctx: ToolContext, customer_type: str, usage_kl: float, concession: bool = False) -> dict[str, Any]:
    if customer_type not in TARIFF:
        raise ValueError(f"unknown customer_type {customer_type!r}")
    if usage_kl < 0 or usage_kl > 100_000:
        raise ValueError("usage_kl out of range")
    t = TARIFF[customer_type]
    tier1 = min(usage_kl, t["tier1_kl_qtr"])
    tier2 = max(0.0, usage_kl - tier1)
    service = t["service"]
    discount = min(service * 0.5, CONCESSION_CAP_QTR) if concession and customer_type == "residential" else 0.0
    usage = tier1 * t["tier1"] + tier2 * t["tier2"]
    total = service - discount + t["wastewater"] + usage
    return {
        "customer_type": customer_type,
        "usage_kl": usage_kl,
        "water_service": round(service, 2),
        "concession_discount": round(discount, 2),
        "wastewater_service": round(t["wastewater"], 2),
        "usage_charge": round(usage, 2),
        "total": round(total, 2),
        "source": "tariffs-2026",
    }


def get_my_account(ctx: ToolContext) -> dict[str, str] | None:
    # Row-level security: in UC the function filters on current_user(), which is the
    # end user when the endpoint runs with on-behalf-of-user auth.
    for r in _table("accounts"):
        if r["owner_upn"] == ctx.user:
            return {k: r[k] for k in ("account_id", "customer_type", "suburb", "concession", "annual_usage_kl", "hardship")}
    return None


def lodge_service_request(ctx: ToolContext, category: str, description: str) -> dict[str, str]:
    digest = hashlib.sha256(f"{ctx.user}|{category}|{description}".encode()).hexdigest()
    return {"reference": f"SR-{int(digest[:8], 16) % 1_000_000:06d}", "category": category, "status": "LODGED"}
