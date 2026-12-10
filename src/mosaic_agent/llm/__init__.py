from .base import ChatModel, ModelTurn, ToolCall
from .local import LocalRuleModel


def get_model(mode: str = "local") -> ChatModel:
    if mode == "databricks":
        from .databricks import DatabricksServingModel

        return DatabricksServingModel()
    return LocalRuleModel()


__all__ = ["ChatModel", "LocalRuleModel", "ModelTurn", "ToolCall", "get_model"]
