.PHONY: install demo test lint eval mlflow-eval mcp bundle-validate

install:
	pip install -e ".[dev,mlflow]"

demo:
	mosaic-agent demo

test:
	pytest

lint:
	ruff check . && ruff format --check .

eval:
	mosaic-agent eval --gate

mlflow-eval:
	python -m mosaic_agent.evaluation.mlflow_eval --experiment local-eval

mcp:
	mosaic-agent serve-mcp

bundle-validate:
	databricks bundle validate -t dev
