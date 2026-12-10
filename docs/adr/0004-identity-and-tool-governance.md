# ADR 0004: Identity, Unity Catalog tools and least privilege

**Status:** accepted

## Decision

- Tools that touch data are **Unity Catalog functions**, not Python in the
  serving container. Grants, lineage and audit apply to them like any table.
- The agent endpoint and the Databricks App use **on-behalf-of-user** auth.
  `get_my_account` filters on `current_user()`, so a customer can only ever
  read their own row, whatever the model is tricked into asking.
- Customers get `EXECUTE` on the functions and no `SELECT` on base tables.
  Analysts get the outages table for Genie and never `accounts`. Sensitive
  flags have a column mask.
- Groups come from Entra ID via SCIM. CI deploys as a service principal with
  GitHub OIDC federation, so there are no long-lived tokens.
- Model keys (Azure OpenAI) live in Key Vault behind a Databricks secret scope
  and are referenced from the serving config, never from code.
