"""
backend/connectors/s3/connector.py — Amazon S3 Prefix Connector.
"""

import hashlib
import json
from typing import Any, Dict, Iterator, List, Optional, Type
from pydantic import BaseModel, Field

from ..base import (
    BaseConnector,
    CanonicalRow,
    CatalogDiscoveryResult,
    ColumnMetadata,
    ConnectionTestResult,
    TableMetadata,
)


class S3Config(BaseModel):
    bucket: str
    prefix: str = ""
    region: str = "us-east-1"
    selected_tables: List[str] = Field(default_factory=list)
    max_objects: int = 200


class S3Connector(BaseConnector):
    type: str = "s3"
    capabilities: List[str] = ["read", "discover", "test"]

    @property
    def config_schema(self) -> Type[BaseModel]:
        return S3Config

    def _client(self, config: Dict[str, Any], credentials: Dict[str, Any]):
        cfg = self.validate_config(config)
        try:
            import boto3
        except ImportError as exc:
            raise RuntimeError("boto3 is required for S3 connectors") from exc
        return boto3.client(
            "s3",
            region_name=cfg.region,
            aws_access_key_id=credentials.get("access_key_id") or None,
            aws_secret_access_key=credentials.get("secret_access_key") or credentials.get("password") or None,
        )

    def test_connection(self, config: Dict[str, Any], credentials: Dict[str, Any]) -> ConnectionTestResult:
        try:
            cfg = self.validate_config(config)
            client = self._client(config, credentials)
            client.list_objects_v2(Bucket=cfg.bucket, Prefix=cfg.prefix, MaxKeys=1)
            return ConnectionTestResult(success=True, message=f"S3 bucket '{cfg.bucket}' reachable.", server_version="Amazon S3")
        except Exception as e:
            return ConnectionTestResult(success=False, message=str(e), refusal_reason="CONNECTION_FAILED")

    def discover(self, config: Dict[str, Any], credentials: Dict[str, Any]) -> CatalogDiscoveryResult:
        cfg = self.validate_config(config)
        client = self._client(config, credentials)
        resp = client.list_objects_v2(Bucket=cfg.bucket, Prefix=cfg.prefix, MaxKeys=cfg.max_objects)
        tables = []
        for obj in resp.get("Contents", []):
            key = obj["Key"]
            tables.append(TableMetadata(
                schema_name=cfg.bucket,
                table_name=key,
                columns=[ColumnMetadata(name="key", data_type="text", nullable=False), ColumnMetadata(name="content", data_type="text", nullable=True)],
                row_estimate=1,
            ))
        return CatalogDiscoveryResult(tables=tables, total_tables=len(tables))

    def fetch_table(
        self,
        config: Dict[str, Any],
        credentials: Dict[str, Any],
        table_name: str,
        chunk_size: int = 500,
        limit: Optional[int] = None,
    ) -> Iterator[List[CanonicalRow]]:
        cfg = self.validate_config(config)
        client = self._client(config, credentials)
        obj = client.get_object(Bucket=cfg.bucket, Key=table_name)
        text_body = obj["Body"].read().decode("utf-8", errors="replace")
        row_dict = {"key": table_name, "content": text_body}
        row_hash = hashlib.sha256(json.dumps(row_dict, sort_keys=True).encode("utf-8")).hexdigest()
        yield [CanonicalRow(record_key=table_name, row_hash=row_hash, data=row_dict)]
