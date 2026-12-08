"""
backend/connectors/mysql/connector.py — MySQL Snapshot & Incremental Connector.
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
from ..postgres.safety import validate_and_resolve_host, SSRFSafetyError


class MySQLConfig(BaseModel):
    host: str
    port: int = 3306
    database: str
    user: str
    selected_tables: List[str] = Field(default_factory=list)
    watermark_column: Optional[str] = None
    last_watermark: Optional[str] = None
    max_rows_per_table: int = 50000


class MySQLConnector(BaseConnector):
    type: str = "mysql"
    capabilities: List[str] = ["read", "discover", "test", "incremental"]

    @property
    def config_schema(self) -> Type[BaseModel]:
        return MySQLConfig

    def _connect(self, config: Dict[str, Any], credentials: Dict[str, Any]):
        cfg = self.validate_config(config)
        resolved_ip, _ = validate_and_resolve_host(cfg.host)
        try:
            import pymysql
        except ImportError as exc:
            raise RuntimeError("pymysql is required for MySQL connectors") from exc
        return pymysql.connect(
            host=resolved_ip,
            port=cfg.port,
            user=cfg.user,
            password=credentials.get("password", ""),
            database=cfg.database,
            connect_timeout=10,
            cursorclass=pymysql.cursors.DictCursor,
        )

    def test_connection(self, config: Dict[str, Any], credentials: Dict[str, Any]) -> ConnectionTestResult:
        try:
            conn = self._connect(config, credentials)
            with conn.cursor() as cur:
                cur.execute("SELECT VERSION() AS v")
                row = cur.fetchone()
            conn.close()
            return ConnectionTestResult(success=True, message="MySQL connection successful.", server_version=str((row or {}).get("v", "MySQL")))
        except SSRFSafetyError as e:
            return ConnectionTestResult(success=False, message=str(e), refusal_reason="SSRF_PROHIBITED")
        except Exception as e:
            return ConnectionTestResult(success=False, message=str(e), refusal_reason="CONNECTION_FAILED")

    def discover(self, config: Dict[str, Any], credentials: Dict[str, Any]) -> CatalogDiscoveryResult:
        cfg = self.validate_config(config)
        conn = self._connect(config, credentials)
        tables: List[TableMetadata] = []
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT table_name FROM information_schema.tables WHERE table_schema = %s AND table_type = 'BASE TABLE'",
                    (cfg.database,),
                )
                for trow in cur.fetchall():
                    tname = trow["table_name"]
                    cur.execute(
                        "SELECT column_name, data_type, is_nullable, column_key FROM information_schema.columns WHERE table_schema = %s AND table_name = %s",
                        (cfg.database, tname),
                    )
                    cols = []
                    pks = []
                    for crow in cur.fetchall():
                        cname = crow["column_name"]
                        is_pk = crow.get("column_key") == "PRI"
                        if is_pk:
                            pks.append(cname)
                        cols.append(ColumnMetadata(name=cname, data_type=crow["data_type"], nullable=(crow["is_nullable"] == "YES"), is_primary_key=is_pk))
                    tables.append(TableMetadata(schema_name=cfg.database, table_name=tname, columns=cols, primary_keys=pks))
        finally:
            conn.close()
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
        safe_table = "`" + table_name.replace("`", "``") + "`"
        conn = self._connect(config, credentials)
        try:
            with conn.cursor() as cur:
                sql = f"SELECT * FROM {safe_table}"
                params: list = []
                if cfg.watermark_column and cfg.last_watermark:
                    safe_wm = "`" + cfg.watermark_column.replace("`", "``") + "`"
                    sql += f" WHERE {safe_wm} > %s"
                    params.append(cfg.last_watermark)
                sql += f" LIMIT {int(limit or cfg.max_rows_per_table)}"
                cur.execute(sql, tuple(params))
                idx = 0
                while True:
                    rows = cur.fetchmany(chunk_size)
                    if not rows:
                        break
                    out = []
                    for r in rows:
                        idx += 1
                        row_dict = json.loads(json.dumps(dict(r), default=str))
                        row_hash = hashlib.sha256(json.dumps(row_dict, sort_keys=True, default=str).encode("utf-8")).hexdigest()
                        out.append(CanonicalRow(record_key=str(idx), row_hash=row_hash, data=row_dict))
                    yield out
        finally:
            conn.close()
