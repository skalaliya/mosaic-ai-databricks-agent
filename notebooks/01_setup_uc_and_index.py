# Databricks notebook source
# MAGIC %md
# MAGIC # 01 · Unity Catalog setup, tools and Vector Search index
# MAGIC Loads the synthetic tables, chunks the policy documents with the same chunker
# MAGIC the agent uses locally, creates a Delta Sync Vector Search index with managed
# MAGIC embeddings, and registers the UC functions the agent calls as tools.

# COMMAND ----------
dbutils.widgets.text("catalog", "harbourline_dev")
dbutils.widgets.text("schema", "customer_ai")
dbutils.widgets.text("vs_endpoint", "vs-customer-ai")
dbutils.widgets.text("embedding_endpoint", "databricks-gte-large-en")
catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
vs_endpoint = dbutils.widgets.get("vs_endpoint")
embedding_endpoint = dbutils.widgets.get("embedding_endpoint")

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}")

# COMMAND ----------
import importlib.resources as res

import pandas as pd

from mosaic_agent.retrieval import load_corpus

tables = res.files("mosaic_agent") / "data" / "tables"
for name in ("outages", "accounts"):
    pdf = pd.read_csv(tables / f"{name}.csv")
    spark.createDataFrame(pdf).write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{catalog}.{schema}.{name}")

chunks = pd.DataFrame(
    [{"chunk_id": c.chunk_id, "doc_id": c.doc_id, "title": c.title, "section": c.section, "citation": c.citation, "text": c.embed_text} for c in load_corpus()]
)
(
    spark.createDataFrame(chunks)
    .write.mode("overwrite")
    .option("delta.enableChangeDataFeed", "true")
    .saveAsTable(f"{catalog}.{schema}.policy_chunks")
)

# COMMAND ----------
from databricks.vector_search.client import VectorSearchClient

vsc = VectorSearchClient()
if vs_endpoint not in [e["name"] for e in vsc.list_endpoints().get("endpoints", [])]:
    vsc.create_endpoint_and_wait(name=vs_endpoint, endpoint_type="STANDARD")

index_name = f"{catalog}.{schema}.policy_chunks_index"
try:
    vsc.get_index(vs_endpoint, index_name).sync()
except Exception:
    vsc.create_delta_sync_index_and_wait(
        endpoint_name=vs_endpoint,
        index_name=index_name,
        source_table_name=f"{catalog}.{schema}.policy_chunks",
        primary_key="chunk_id",
        pipeline_type="TRIGGERED",
        embedding_source_column="text",
        embedding_model_endpoint_name=embedding_endpoint,
    )

# COMMAND ----------
from pathlib import Path

sql_text = Path("../sql/uc_functions.sql").read_text().replace("${catalog}", catalog).replace("${schema}", schema)
# Statements are separated by a blank line after ";". Drop comment-only lines, keep the SQL.
for block in sql_text.split(";\n\n"):
    stmt = "\n".join(line for line in block.splitlines() if not line.lstrip().startswith("--")).strip().rstrip(";")
    if stmt:
        spark.sql(stmt)

display(spark.sql(f"SHOW USER FUNCTIONS IN {catalog}.{schema}"))
