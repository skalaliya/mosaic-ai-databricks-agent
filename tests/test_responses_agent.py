import pytest

pytest.importorskip("mlflow.pyfunc")


def test_responses_agent_round_trip(agent):
    from mlflow.types.responses import ResponsesAgentRequest

    from mosaic_agent.agent.responses_agent import MosaicResponsesAgent

    ra = MosaicResponsesAgent(agent)
    resp = ra.predict(
        ResponsesAgentRequest(input=[{"role": "user", "content": "Show my account usage"}], custom_inputs={"user": "alex@example.com"})
    )
    item = resp.output[0]
    text = item["content"][0]["text"] if isinstance(item, dict) else item.content[0]["text"]
    assert "ACC-1001" in text
    assert resp.custom_outputs["tool_calls"] == ["get_my_account"]
