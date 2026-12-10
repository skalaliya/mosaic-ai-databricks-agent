# Genie space: Outage operations

Natural-language analytics for operations staff, alongside the customer agent.
The agent answers customers; Genie answers analysts ("how many P1 outages in
Northbridge this year?"). The Multi-Agent Supervisor pattern in
docs/adr/0001-agent-bricks-vs-code-first.md can route analyst questions to this
space as one of its sub-agents.

**Tables (Unity Catalog):** `harbourline_<env>.customer_ai.outages`
(no access to `accounts`; analysts are not granted it, see sql/grants.sql).

**General instructions**
- "Outage" means a row in `outages`; `ACTIVE` and `PLANNED` are open, `RESTORED` is closed.
- Priority P1 is the most urgent. Response targets: P1 1 hour, P2 3 hours, P3 2 business days.
- Report times in Australia/Sydney.

**Example SQL (trusted answers)**

```sql
-- Open outages by priority
SELECT priority, count(*) AS outages, sum(properties_affected) AS properties
FROM outages WHERE status IN ('ACTIVE', 'PLANNED')
GROUP BY priority ORDER BY priority;

-- Average planned duration in hours by suburb
SELECT suburb, avg((unix_timestamp(estimated_restoration) - unix_timestamp(started_at)) / 3600) AS avg_hours
FROM outages GROUP BY suburb;
```

**Sample questions:** Which suburbs have an active outage? How many properties are
affected by P1 outages? What caused the most outages?

The space is created from the UI or the Genie API (`POST /api/2.0/genie/spaces`)
with the instructions and SQL above.
