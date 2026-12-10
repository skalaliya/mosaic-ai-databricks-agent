"""MLflow ``ResponsesAgent`` wrapper: the unit that gets logged, registered in
Unity Catalog and deployed with ``databricks.agents.deploy`` (Mosaic AI Agent
Framework). The deployed endpoint gets the Review App, inference tables and
production monitoring for free.

Logged with models-from-code (see notebooks/02_log_register_deploy.py), so this
file ends with ``mlflow.models.set_model``.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Generator

import mlflow
from mlflow.pyfunc import ResponsesAgent
from mlflow.types.responses import ResponsesAgentRequest, ResponsesAgentResponse, ResponsesAgentStreamEvent

from .graph import CustomerAgent


class MosaicResponsesAgent(ResponsesAgent):
    def __init__(self, agent: CustomerAgent | None = None) -> None:
        self.agent = agent or CustomerAgent()

    @staticmethod
    def _user(request: ResponsesAgentRequest) -> str:
        # With on-behalf-of-user auth the serving container sees the caller's identity;
        # custom_inputs.user lets evaluation and the Review App impersonate test users.
        custom = request.custom_inputs or {}
        ctx = request.context
        return custom.get("user") or (ctx.user_id if ctx and ctx.user_id else "anonymous")

    def predict(self, request: ResponsesAgentRequest) -> ResponsesAgentResponse:
        msgs = self.prep_msgs_for_cc_llm([i.model_dump() for i in request.input])
        history = [m for m in msgs[:-1] if m["role"] in ("user", "assistant") and m.get("content")]
        result = self.agent.ask(msgs[-1]["content"], user=self._user(request), history=history)
        item = self.create_text_output_item(text=result.answer, id=str(uuid.uuid4()))
        return ResponsesAgentResponse(
            output=[item],
            custom_outputs={
                "citations": result.citations,
                "tool_calls": result.tool_calls,
                "guardrails": result.guardrails,
                "blocked": result.blocked,
            },
        )

    def predict_stream(self, request: ResponsesAgentRequest) -> Generator[ResponsesAgentStreamEvent, None, None]:
        response = self.predict(request)
        for item in response.output:
            yield ResponsesAgentStreamEvent(type="response.output_item.done", item=item)


# When served, model_config (set at log time in notebook 02) selects Databricks mode.
_cfg = mlflow.models.ModelConfig(development_config={"mode": os.getenv("MOSAIC_AGENT_MODE", "local")})
for key, env in {"mode": "MOSAIC_AGENT_MODE", "catalog": "UC_CATALOG", "schema": "UC_SCHEMA", "llm_endpoint": "LLM_ENDPOINT"}.items():
    value = _cfg.to_dict().get(key)
    if value:
        os.environ[env] = str(value)

AGENT = MosaicResponsesAgent()
mlflow.models.set_model(AGENT)
