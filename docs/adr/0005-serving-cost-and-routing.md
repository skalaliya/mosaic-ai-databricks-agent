# ADR 0005: Model serving, AI Gateway and cost

**Status:** accepted

## Decision

- All model traffic goes through **Mosaic AI Gateway**: per-user QPM and
  endpoint TPM limits, input PII **block** and output PII **mask**, safety
  filters, usage tracking and inference tables.
- Start on **pay-per-token** Foundation Model APIs in dev and test. Move prod to
  **provisioned throughput** only when sustained traffic makes it cheaper and
  latency SLOs need it; the break-even is checked from `system.serving.endpoint_usage`.
- Azure OpenAI is registered as an **external model** for teams already
  contracted on it, with Gateway fallback to a Foundation Model endpoint on 429/5xx.
- Token budget per request is enforced in the app as well (`GatewayPolicy`),
  injection is refused before the model is called, and the agent is capped at
  three tool rounds.

## Levers, roughly in order of impact

1. Refuse or abstain early (no model call for blocked prompts).
2. Keep retrieved context small: three re-ranked chunks, section-sized.
3. Smallest model that passes the evaluation gate; compare with the same set.
4. Scale-to-zero for dev and test agent endpoints.
