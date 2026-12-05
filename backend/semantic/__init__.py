"""
backend/semantic — Semantic Layer Catalog & Structured Executor.
Stage D of Ragify Connections.
"""
from semantic.catalog import (
    COMMON_SYNONYMS,
    list_semantic_tables,
    get_semantic_table,
    register_semantic_table,
    register_semantic_column,
    register_metric,
    auto_register_source_table,
)
from semantic.executor import (
    SemanticExecutor,
    SemanticQueryResult,
)

__all__ = [
    "COMMON_SYNONYMS",
    "list_semantic_tables",
    "get_semantic_table",
    "register_semantic_table",
    "register_semantic_column",
    "register_metric",
    "auto_register_source_table",
    "SemanticExecutor",
    "SemanticQueryResult",
]
