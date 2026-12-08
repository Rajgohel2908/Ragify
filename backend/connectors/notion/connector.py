"""
backend/connectors/notion/connector.py — Notion Workspace Pages Connector (REST v1 via httpx).
"""

import hashlib
import json
from typing import Any, Dict, Iterator, List, Optional, Type
import httpx
from pydantic import BaseModel, Field

from ..base import (
    BaseConnector,
    CanonicalRow,
    CatalogDiscoveryResult,
    ColumnMetadata,
    ConnectionTestResult,
    TableMetadata,
)


class NotionConfig(BaseModel):
    selected_tables: List[str] = Field(default_factory=list)
    max_pages: int = 50


class NotionConnector(BaseConnector):
    type: str = "notion"
    capabilities: List[str] = ["read", "discover", "test"]

    @property
    def config_schema(self) -> Type[BaseModel]:
        return NotionConfig

    def _headers(self, credentials: Dict[str, Any]) -> Dict[str, str]:
        token = (credentials.get("api_key") or credentials.get("password") or "").strip()
        if not token:
            raise ValueError("Notion integration token is required.")
        return {
            "Authorization": f"Bearer {token}",
            "Notion-Version": "2022-06-28",
            "Content-Type": "application/json",
        }

    def test_connection(self, config: Dict[str, Any], credentials: Dict[str, Any]) -> ConnectionTestResult:
        try:
            self.validate_config(config)
            with httpx.Client(timeout=10.0) as client:
                r = client.get("https://api.notion.com/v1/users/me", headers=self._headers(credentials))
                r.raise_for_status()
            return ConnectionTestResult(success=True, message="Notion API reachable.", server_version="Notion 2022-06-28")
        except Exception as e:
            return ConnectionTestResult(success=False, message=str(e), refusal_reason="CONNECTION_FAILED")

    def discover(self, config: Dict[str, Any], credentials: Dict[str, Any]) -> CatalogDiscoveryResult:
        cfg = self.validate_config(config)
        with httpx.Client(timeout=15.0) as client:
            r = client.post(
                "https://api.notion.com/v1/search",
                headers=self._headers(credentials),
                json={"filter": {"value": "page", "property": "object"}, "page_size": cfg.max_pages},
            )
            r.raise_for_status()
            pages = r.json().get("results", [])
        tables = [
            TableMetadata(
                schema_name="notion",
                table_name=p["id"],
                columns=[ColumnMetadata(name="page_id", data_type="text", nullable=False), ColumnMetadata(name="content", data_type="text", nullable=True)],
                row_estimate=1,
            )
            for p in pages
        ]
        return CatalogDiscoveryResult(tables=tables, total_tables=len(tables))

    def fetch_table(
        self,
        config: Dict[str, Any],
        credentials: Dict[str, Any],
        table_name: str,
        chunk_size: int = 500,
        limit: Optional[int] = None,
    ) -> Iterator[List[CanonicalRow]]:
        with httpx.Client(timeout=20.0) as client:
            r = client.get(
                f"https://api.notion.com/v1/blocks/{table_name}/children",
                headers=self._headers(credentials),
            )
            r.raise_for_status()
            blocks = r.json().get("results", [])
            texts = []
            for b in blocks:
                btype = b.get("type")
                rich = (b.get(btype) or {}).get("rich_text") or []
                line = "".join(rt.get("plain_text", "") for rt in rich)
                if line:
                    texts.append(line)
            row_dict = {"page_id": table_name, "content": "\n".join(texts)}
            row_hash = hashlib.sha256(json.dumps(row_dict, sort_keys=True).encode("utf-8")).hexdigest()
            yield [CanonicalRow(record_key=table_name, row_hash=row_hash, data=row_dict)]
