-- Unity Catalog functions used as agent tools.
-- Deployed by notebooks/01_setup_uc_and_index.py with ${catalog}/${schema} substituted.
-- The COMMENTs are what the model sees as tool and parameter descriptions, so they
-- are written for the LLM, not for humans browsing the catalog.

CREATE OR REPLACE FUNCTION ${catalog}.${schema}.get_outage_status(
  suburb STRING COMMENT 'Suburb name, for example Northbridge'
)
RETURNS TABLE (outage_id STRING, suburb STRING, status STRING, priority STRING, estimated_restoration TIMESTAMP, cause STRING)
COMMENT 'Current and planned water outages for a suburb. Returns no rows if there are none.'
RETURN
  SELECT outage_id, suburb, status, priority, estimated_restoration, cause
  FROM ${catalog}.${schema}.outages
  WHERE lower(suburb) = lower(trim(get_outage_status.suburb))
    AND status IN ('ACTIVE', 'PLANNED', 'RESTORED');

CREATE OR REPLACE FUNCTION ${catalog}.${schema}.estimate_quarterly_bill(
  customer_type STRING COMMENT 'residential or business',
  usage_kl DOUBLE COMMENT 'Water used this quarter in kilolitres',
  concession BOOLEAN COMMENT 'True if the customer holds an eligible pensioner concession'
)
RETURNS STRING
LANGUAGE PYTHON
COMMENT 'Estimate a quarterly water bill (FY2026 tariffs). Returns JSON with the breakdown and total in AUD.'
AS $$
import json
tariff = {
    "residential": {"service": 78.40, "wastewater": 152.10, "tier1": 2.61, "tier2": 3.12, "tier1_kl_qtr": 75.0},
    "business": {"service": 96.00, "wastewater": 0.0, "tier1": 2.61, "tier2": 2.61, "tier1_kl_qtr": float("inf")},
}
if customer_type not in tariff or usage_kl is None or not (0 <= usage_kl <= 100000):
    return json.dumps({"error": "invalid input"})
t = tariff[customer_type]
tier1 = min(usage_kl, t["tier1_kl_qtr"])
tier2 = max(0.0, usage_kl - tier1)
discount = min(t["service"] * 0.5, 40.0) if concession and customer_type == "residential" else 0.0
usage = tier1 * t["tier1"] + tier2 * t["tier2"]
total = t["service"] - discount + t["wastewater"] + usage
return json.dumps({"usage_charge": round(usage, 2), "concession_discount": round(discount, 2), "total": round(total, 2)})
$$;

-- Row-level scoping: current_user() is the end user when the agent endpoint runs
-- with on-behalf-of-user authentication, so a customer can only ever see their own row.
CREATE OR REPLACE FUNCTION ${catalog}.${schema}.get_my_account()
RETURNS TABLE (account_id STRING, customer_type STRING, suburb STRING, concession BOOLEAN, annual_usage_kl DOUBLE, hardship BOOLEAN)
COMMENT 'Summary of the signed-in customer''s own account. Never returns other customers.'
RETURN
  SELECT account_id, customer_type, suburb, concession, annual_usage_kl, hardship
  FROM ${catalog}.${schema}.accounts
  WHERE owner_upn = current_user();

-- Write tool. The agent only calls it after explicit user confirmation (enforced in
-- the tool registry), and the function itself validates inputs.
CREATE OR REPLACE FUNCTION ${catalog}.${schema}.lodge_service_request(
  category STRING COMMENT 'One of leak, meter, water_quality, billing',
  description STRING COMMENT 'Short description from the customer'
)
RETURNS STRING
LANGUAGE PYTHON
COMMENT 'Lodge a service request and return its reference number. Only call after the customer confirms.'
AS $$
import hashlib
if category not in ("leak", "meter", "water_quality", "billing") or not description or len(description) > 500:
    return "ERROR: invalid request"
digest = hashlib.sha256(f"{category}|{description}".encode()).hexdigest()
return f"SR-{int(digest[:8], 16) % 1000000:06d}"
$$;
