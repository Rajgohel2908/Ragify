"""
backend/connectors/registry.py — Connector adapter factory.
"""

from .base import BaseConnector
from .postgres.connector import PostgresConnector
from .mysql.connector import MySQLConnector
from .s3.connector import S3Connector
from .gdrive.connector import GDriveConnector
from .notion.connector import NotionConnector

CONNECTOR_REGISTRY = {
    "postgres": PostgresConnector,
    "mysql": MySQLConnector,
    "s3": S3Connector,
    "gdrive": GDriveConnector,
    "notion": NotionConnector,
}


def get_connector_impl(connector_type: str) -> BaseConnector:
    cls = CONNECTOR_REGISTRY.get((connector_type or "postgres").strip().lower())
    if not cls:
        raise ValueError(f"Unsupported connector type: {connector_type}")
    return cls()
