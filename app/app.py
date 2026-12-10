"""Databricks App: a minimal chat UI over the deployed agent endpoint.

Runs with on-behalf-of-user auth: the app forwards the signed-in user's token
(x-forwarded-access-token), so Unity Catalog permissions and the agent's
row-level scoping apply to the real user, not the app's service principal.
"""

from __future__ import annotations

import os

import streamlit as st
from databricks.sdk import WorkspaceClient
from databricks.sdk.config import Config

ENDPOINT = os.getenv("AGENT_ENDPOINT", "agents_harbourline_dev-customer_ai-customer_agent")

st.set_page_config(page_title="Harbourline assistant", page_icon="💧")
st.title("Harbourline Water assistant")
st.caption("Reference implementation · synthetic data · answers cite their sources")

user_token = st.context.headers.get("x-forwarded-access-token")
client = (
    WorkspaceClient(config=Config(host=os.getenv("DATABRICKS_HOST"), token=user_token, auth_type="pat"))
    if user_token
    else WorkspaceClient()
)
openai = client.serving_endpoints.get_open_ai_client()

if "history" not in st.session_state:
    st.session_state.history = []

for msg in st.session_state.history:
    st.chat_message(msg["role"]).write(msg["content"])

if prompt := st.chat_input("Ask about outages, bills, restrictions or your account"):
    st.session_state.history.append({"role": "user", "content": prompt})
    st.chat_message("user").write(prompt)
    resp = openai.responses.create(model=ENDPOINT, input=st.session_state.history)
    answer = resp.output_text
    st.session_state.history.append({"role": "assistant", "content": answer})
    st.chat_message("assistant").write(answer)
