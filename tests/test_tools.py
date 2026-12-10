import pytest

from mosaic_agent.tools import ToolContext, ToolError, default_registry


@pytest.fixture
def reg():
    return default_registry()


def test_bill_estimate_tiers_and_concession(reg):
    out = reg.call("estimate_quarterly_bill", {"customer_type": "residential", "usage_kl": 90, "concession": True}, ToolContext())
    # 75 kL at $2.61 + 15 kL at $3.12, service 78.40 minus 50% concession, wastewater 152.10
    assert out["usage_charge"] == 242.55
    assert out["concession_discount"] == 39.20
    assert out["total"] == 433.85


def test_business_bill_is_flat_rate(reg):
    out = reg.call("estimate_quarterly_bill", {"customer_type": "business", "usage_kl": 200}, ToolContext())
    assert out["total"] == 618.00


def test_account_lookup_is_scoped_to_caller(reg):
    assert reg.call("get_my_account", {}, ToolContext(user="alex@example.com"))["account_id"] == "ACC-1001"
    assert reg.call("get_my_account", {}, ToolContext(user="mallory@example.com")) is None


def test_unexpected_arguments_are_rejected(reg):
    with pytest.raises(ToolError, match="unexpected"):
        reg.call("get_my_account", {"owner_upn": "priya@example.com"}, ToolContext(user="alex@example.com"))


def test_write_tools_need_confirmation_and_are_capped(reg):
    args = {"category": "leak", "description": "front yard"}
    with pytest.raises(ToolError, match="confirm"):
        reg.call("lodge_service_request", args, ToolContext(user="a"))
    ctx = ToolContext(user="a", confirmed_write=True)
    assert reg.call("lodge_service_request", args, ctx)["reference"].startswith("SR-")
    with pytest.raises(ToolError, match="limit"):
        reg.call("lodge_service_request", args, ctx)


def test_unknown_tool(reg):
    with pytest.raises(ToolError):
        reg.call("drop_table", {}, ToolContext())


def test_schemas_are_openai_function_tools(reg):
    names = {s["function"]["name"] for s in reg.schemas()}
    assert {"search_policies", "get_outage_status", "estimate_quarterly_bill", "get_my_account", "lodge_service_request"} == names
