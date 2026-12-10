# Databricks notebook source
# MAGIC %md
# MAGIC # 02 · Log, register and deploy the agent (Mosaic AI Agent Framework)
# MAGIC Logs `responses_agent.py` with models-from-code, declares every resource it
# MAGIC touches (so the serving container gets automatic auth passthrough), registers
# MAGIC it in Unity Catalog and, when `deploy=true`, deploys it with `agents.deploy`.

# COMMAND ----------
dbutils.widgets.text("catalog", "harbourline_dev")
dbutils.widgets.text("schema", "customer_ai")
dbutils.widgets.text("llm_endpoint", "databricks-claude-sonnet-4")
dbutils.widgets.text("deploy", "false")
catalog, schema = dbutils.widgets.get("catalog"), dbutils.widgets.get("schema")
llm_endpoint = dbutils.widgets.get("llm_endpoint")
uc_model = f"{catalog}.{schema}.customer_agent"

# COMMAND ----------
from pathlib import Path

import mlflow
from mlflow.models.resources import DatabricksFunction, DatabricksServingEndpoint, DatabricksTable, DatabricksVectorSearchIndex

import mosaic_agent.agent.responses_agent as ra

mlflow.set_registry_uri("databricks-uc")
resources = [
    DatabricksServingEndpoint(endpoint_name=llm_endpoint),
    DatabricksVectorSearchIndex(index_name=f"{catalog}.{schema}.policy_chunks_index"),
    DatabricksTable(table_name=f"{catalog}.{schema}.outages"),
    *[DatabricksFunction(function_name=f"{catalog}.{schema}.{fn}") for fn in ("get_outage_status", "estimate_quarterly_bill", "get_my_account", "lodge_service_request")],
]

with mlflow.start_run(run_name="customer-agent"):
    info = mlflow.pyfunc.log_model(
        name="agent",
        python_model=ra.__file__,
        resources=resources,
        code_paths=[str(Path(ra.__file__).parents[1])],  # ships the mosaic_agent package with the model
        pip_requirements=["langgraph>=0.6", "mlflow>=3.1", "databricks-sdk>=0.50", "databricks-vectorsearch>=0.50", "unitycatalog-ai[databricks]", "openai>=1.40"],
        input_example={"input": [{"role": "user", "content": "Is there an outage in Northbridge?"}]},
        model_config={"mode": "databricks", "catalog": catalog, "schema": schema, "llm_endpoint": llm_endpoint},
    )
version = mlflow.register_model(info.model_uri, uc_model).version
dbutils.jobs.taskValues.set("model_version", version)
print(uc_model, version)

# COMMAND ----------
if dbutils.widgets.get("deploy") == "true":
    from databricks import agents

    version = dbutils.jobs.taskValues.get("log_register_agent", "model_version")
    deployment = agents.deploy(uc_model, version, scale_to_zero=True, tags={"project": "mosaic-agent"})
    print(deployment.query_endpoint, deployment.review_app_url)
