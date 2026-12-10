import os

import pytest

os.environ.setdefault("MOSAIC_AGENT_MODE", "local")
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")


@pytest.fixture(scope="session")
def agent():
    from mosaic_agent.agent import CustomerAgent
    from mosaic_agent.guardrails import GatewayPolicy

    return CustomerAgent(gateway=GatewayPolicy(calls_per_minute=10_000))
