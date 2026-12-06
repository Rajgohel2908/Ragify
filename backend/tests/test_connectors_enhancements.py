"""
tests/test_connectors_enhancements.py — Unit tests for:
1. PostgreSQL connection string URI parsing (host, port, db, user, password, sslmode)
2. PostgresConfig normalization of `tables` -> `selected_tables`
3. ConnectionTestResult with `discovered_tables` & `remediation_sql`
"""

import pytest
from unittest.mock import MagicMock, patch
from connectors.base import CatalogDiscoveryResult, ConnectionTestResult, TableMetadata
from connectors.postgres.connector import PostgresConfig, PostgresConnector, parse_postgres_connection_string
from routers.connectors import _resolve_config_and_secret


def test_parse_postgres_connection_string_full():
    uri = "postgresql://reader_user:p%40ss%21word@db.supabase.co:6543/school_db?sslmode=verify-full"
    parsed = parse_postgres_connection_string(uri)
    assert parsed["host"] == "db.supabase.co"
    assert parsed["port"] == 6543
    assert parsed["database"] == "school_db"
    assert parsed["user"] == "reader_user"
    assert parsed["password"] == "p@ss!word"
    assert parsed["sslmode"] == "verify-full"


def test_parse_postgres_connection_string_defaults():
    uri = "postgres://alice:secret@localhost/mydb"
    parsed = parse_postgres_connection_string(uri)
    assert parsed["host"] == "localhost"
    assert parsed["port"] == 5432
    assert parsed["database"] == "mydb"
    assert parsed["sslmode"] == "require"


def test_postgres_config_normalizes_tables_to_selected_tables():
    cfg = PostgresConfig(
        host="db.example.com",
        database="app",
        user="reader",
        tables=["public.students", "public.courses"],
    )
    assert cfg.selected_tables == ["public.students", "public.courses"]


def test_resolve_config_and_secret_from_connection_string():
    cfg, secret = _resolve_config_and_secret(
        config={"tables": ["public.users"]},
        secret=None,
        connection_string="postgresql://rag_reader:topsecret@pg.internal:5432/prod?sslmode=require",
    )
    assert cfg["host"] == "pg.internal"
    assert cfg["database"] == "prod"
    assert cfg["selected_tables"] == ["public.users"]
    assert secret == "topsecret"


def test_connection_test_result_supports_discovered_tables():
    res = ConnectionTestResult(
        success=True,
        message="OK",
        discovered_tables=[
            TableMetadata(schema_name="public", table_name="students", full_name="public.students", estimated_rows=120)
        ],
    )
    assert len(res.discovered_tables) == 1
    assert res.discovered_tables[0].full_name == "public.students"


def test_postgres_test_connection_discovers_tables():
    conn_mock = MagicMock()
    cur_mock = MagicMock()
    cur_mock.fetchone.return_value = ("PostgreSQL 15.8",)
    conn_mock.cursor.return_value = cur_mock

    sample_table = TableMetadata(
        schema_name="public",
        table_name="students",
        full_name="public.students",
        estimated_rows=42,
    )

    connector = PostgresConnector()
    with patch.object(connector, "_get_connection", return_value=conn_mock), \
         patch("connectors.postgres.connector.check_connection_privileges"), \
         patch.object(connector, "discover", return_value=CatalogDiscoveryResult(tables=[sample_table])):
        res = connector.test_connection(
            {"host": "db.example.com", "database": "app", "user": "ragify_reader"},
            {"password": "pw"},
        )

    assert res.success is True
    assert res.server_version == "PostgreSQL 15.8"
    assert res.discovered_tables is not None
    assert len(res.discovered_tables) == 1
    assert res.discovered_tables[0].full_name == "public.students"
