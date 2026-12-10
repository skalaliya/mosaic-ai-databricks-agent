-- Least privilege for the agent. Customers (the Entra ID group synced by SCIM) can
-- execute the tool functions but cannot SELECT the underlying tables directly;
-- functions run with the definer's rights and filter by current_user().

GRANT USE CATALOG ON CATALOG ${catalog} TO `${agent_users_group}`;
GRANT USE SCHEMA ON SCHEMA ${catalog}.${schema} TO `${agent_users_group}`;
GRANT EXECUTE ON FUNCTION ${catalog}.${schema}.get_outage_status TO `${agent_users_group}`;
GRANT EXECUTE ON FUNCTION ${catalog}.${schema}.estimate_quarterly_bill TO `${agent_users_group}`;
GRANT EXECUTE ON FUNCTION ${catalog}.${schema}.get_my_account TO `${agent_users_group}`;
GRANT EXECUTE ON FUNCTION ${catalog}.${schema}.lodge_service_request TO `${agent_users_group}`;
GRANT SELECT ON TABLE ${catalog}.${schema}.policy_chunks_index TO `${agent_users_group}`;

-- Analysts get the Genie space tables (outages) but never accounts.
GRANT SELECT ON TABLE ${catalog}.${schema}.outages TO `harbourline-analysts`;

-- Mask concession and hardship flags for anyone outside the privacy-approved group.
CREATE OR REPLACE FUNCTION ${catalog}.${schema}.mask_sensitive_flag(flag BOOLEAN)
RETURNS BOOLEAN
RETURN CASE WHEN is_account_group_member('harbourline-privacy-approved') THEN flag ELSE NULL END;

ALTER TABLE ${catalog}.${schema}.accounts ALTER COLUMN hardship SET MASK ${catalog}.${schema}.mask_sensitive_flag;
