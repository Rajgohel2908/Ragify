"""
backend/connectors/gdrive/connector.py — Google Drive Folder Connector (REST v3 via httpx).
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


class GDriveConfig(BaseModel):
    folder_id: str = "root"
    selected_tables: List[str] = Field(default_factory=list)
    max_files: int = 100


class GDriveConnector(BaseConnector):
    type: str = "gdrive"
    capabilities: List[str] = ["read", "discover", "test"]

    @property
    def config_schema(self) -> Type[BaseModel]:
        return GDriveConfig

    def _headers(self, credentials: Dict[str, Any]) -> Dict[str, str]:
        token = (credentials.get("access_token") or credentials.get("password") or "").strip()
        if not token:
            raise ValueError("Google Drive OAuth access token is required.")
        return {"Authorization": f"Bearer {token}"}

    def test_connection(self, config: Dict[str, Any], credentials: Dict[str, Any]) -> ConnectionTestResult:
        try:
            self.validate_config(config)
            with httpx.Client(timeout=10.0) as client:
                r = client.get("https://www.googleapis.com/drive/v3/about?fields=user", headers=self._headers(credentials))
                r.raise_for_status()
            return ConnectionTestResult(success=True, message="Google Drive API reachable.", server_version="Drive v3")
        except Exception as e:
            return ConnectionTestResult(success=False, message=str(e), refusal_reason="CONNECTION_FAILED")

    def discover(self, config: Dict[str, Any], credentials: Dict[str, Any]) -> CatalogDiscoveryResult:
        cfg = self.validate_config(config)
        q = f"'{cfg.folder_id}' in parents and trashed = false"
        with httpx.Client(timeout=15.0) as client:
            r = client.get(
                "https://www.googleapis.com/drive/v3/files",
                headers=self._headers(credentials),
                params={"q": q, "pageSize": cfg.max_files, "fields": "files(id,name,mimeType)"},
            )
            r.raise_for_status()
            files = r.json().get("files", [])
        tables = [
            TableMetadata(
                schema_name="gdrive",
                table_name=f["id"],
                columns=[ColumnMetadata(name="name", data_type="text", nullable=False), ColumnMetadata(name="content", data_type="text", nullable=True)],
                row_estimate=1,
            )
            for f in files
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
                f"https://www.googleapis.com/drive/v3/files/{table_name}",
                headers=self._headers(credentials),
                params={"alt": "media"},
            )
            r.raise_for_status()
            row_dict = {"file_id": table_name, "content": r.text}
            row_hash = hashlib.sha256(json.dumps(row_dict, sort_keys=True).encode("utf-8")).hexdigest()
            yield [CanonicalRow(record_key=table_name, row_hash=row_hash, data=row_dict)]
