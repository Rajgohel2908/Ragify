"""
backend/connectors/base.py — Connector Service Provider Interface (SPI).
Defines abstract connector contract, data classes, and validation primitives.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, Iterator, List, Optional, Type
from pydantic import BaseModel, Field


class ColumnMetadata(BaseModel):
    name: str
    data_type: str
    is_primary_key: bool = False
    is_nullable: bool = True
    is_excluded: bool = False
    exclusion_reason: Optional[str] = None


class TableMetadata(BaseModel):
    schema_name: str
    table_name: str
    full_name: str
    estimated_rows: int = 0
    columns: List[ColumnMetadata] = Field(default_factory=list)
    primary_keys: List[str] = Field(default_factory=list)


class CatalogDiscoveryResult(BaseModel):
    tables: List[TableMetadata] = Field(default_factory=list)
    total_tables: int = 0
    warning: Optional[str] = None


class ConnectionTestResult(BaseModel):
    success: bool
    message: str
    refusal_reason: Optional[str] = None
    remediation_snippet: Optional[str] = None
    remediation_sql: Optional[str] = None
    server_version: Optional[str] = None
    discovered_tables: Optional[List[TableMetadata]] = None


class CanonicalRow(BaseModel):
    record_key: str
    row_hash: str
    data: Dict[str, Any]


class SyncDiffStats(BaseModel):
    added: int = 0
    changed: int = 0
    removed: int = 0
    unchanged: int = 0

    def to_dict(self) -> Dict[str, int]:
        return {
            "added": self.added,
            "changed": self.changed,
            "removed": self.removed,
            "unchanged": self.unchanged,
        }


class BaseConnector(ABC):
    """
    Abstract Connector SPI.
    All external data source integrations implement this contract.
    Capabilities are read-only in this version.
    """

    type: str
    capabilities: List[str] = ["read", "discover", "test"]

    @property
    @abstractmethod
    def config_schema(self) -> Type[BaseModel]:
        """Pydantic model class for connector configuration."""
        pass

    def validate_config(self, raw_config: Dict[str, Any]) -> BaseModel:
        """Validate raw dictionary against config_schema."""
        return self.config_schema.model_validate(raw_config)

    @abstractmethod
    def test_connection(
        self,
        config: Dict[str, Any],
        credentials: Dict[str, Any],
    ) -> ConnectionTestResult:
        """Validate network, SSRF safety, authentication, and least-privilege enforcement."""
        pass

    @abstractmethod
    def discover(
        self,
        config: Dict[str, Any],
        credentials: Dict[str, Any],
    ) -> CatalogDiscoveryResult:
        """Discover available schemas, tables, columns, and default exclusions."""
        pass

    @abstractmethod
    def fetch_table(
        self,
        config: Dict[str, Any],
        credentials: Dict[str, Any],
        table_name: str,
        chunk_size: int = 500,
        limit: Optional[int] = None,
    ) -> Iterator[List[CanonicalRow]]:
        """Stream chunks of canonical rows under read-only transaction."""
        pass
