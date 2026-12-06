"""
backend/connectors/postgres/connector.py — PostgreSQL Snapshot Connector.

Implements BaseConnector SPI for PostgreSQL databases:
- SSRF & DNS pre-resolution via safety.py
- Least-privilege validation via privilege.py
- Catalog discovery with automated sensitive column exclusion
- Chunked server-side cursor extraction under read-only transaction
- Deterministic SHA-256 row hashing
"""

import hashlib
import json
import logging
import os
import re
from typing import Any, Dict, Iterator, List, Optional, Type
from urllib.parse import urlparse, parse_qs, unquote
import psycopg2
from psycopg2.extras import RealDictCursor
from pydantic import BaseModel, Field, model_validator

from ..base import (
    BaseConnector,
    CatalogDiscoveryResult,
    ColumnMetadata,
    ConnectionTestResult,
    TableMetadata,
    CanonicalRow,
)
from .privilege import check_connection_privileges, PrivilegeRefusalError, LEAST_PRIVILEGE_REMEDIATION_SNIPPET
from .safety import validate_and_resolve_host, SSRFSafetyError

logger = logging.getLogger("locus.connectors.postgres")

SENSITIVE_COLUMN_PATTERN = re.compile(
    r"(?i)(password|secret|hash|salt|token|api[_-]?key|ssn|credit[_-]?card)"
)


def parse_postgres_connection_string(uri: str) -> Dict[str, Any]:
    """
    Parse a PostgreSQL URI (postgresql://user:pass@host:5432/dbname?sslmode=require)
    into structured config fields + password.
    """
    raw = (uri or "").strip()
    if not raw:
        raise ValueError("Connection string cannot be empty.")
    if not (raw.startswith("postgres://") or raw.startswith("postgresql://")):
        raise ValueError("Connection string must start with postgres:// or postgresql://")

    parsed = urlparse(raw)
    if not parsed.hostname:
        raise ValueError("Connection string is missing a hostname.")

    db_name = (parsed.path or "").lstrip("/")
    if not db_name:
        raise ValueError("Connection string is missing a database name.")

    qs = parse_qs(parsed.query or "")
    sslmode = (qs.get("sslmode", ["require"])[0] or "require").strip().lower()

    return {
        "host": parsed.hostname,
        "port": parsed.port or 5432,
        "database": unquote(db_name),
        "user": unquote(parsed.username or ""),
        "password": unquote(parsed.password or ""),
        "sslmode": sslmode,
    }


class PostgresConfig(BaseModel):
    host: str
    port: int = 5432
    database: str
    user: str
    sslmode: str = "require"
    ca_cert: Optional[str] = None
    selected_tables: List[str] = Field(default_factory=list)
    max_rows_per_table: int = 50000

    @model_validator(mode="before")
    @classmethod
    def _normalize_tables_key(cls, data: Any) -> Any:
        if isinstance(data, dict):
            d = dict(data)
            if not d.get("selected_tables") and d.get("tables"):
                d["selected_tables"] = d["tables"]
            return d
        return data


class PostgresConnector(BaseConnector):
    type: str = "postgres"
    capabilities: List[str] = ["read", "discover", "test"]

    @property
    def config_schema(self) -> Type[BaseModel]:
        return PostgresConfig

    def _get_connection(
        self,
        config: Dict[str, Any],
        credentials: Dict[str, Any],
    ) -> psycopg2.extensions.connection:
        """
        Create a secure connection to PostgreSQL.
        Enforces SSRF pre-resolution and sslmode constraints.
        """
        cfg = self.validate_config(config)
        host = cfg.host
        port = cfg.port
        database = cfg.database
        user = cfg.user
        sslmode = cfg.sslmode.lower()
        password = credentials.get("password", "")

        # 1. Enforce sslmode rules
        if sslmode == "disable":
            allow_insecure = os.getenv("ALLOW_INSECURE_DB", "0").lower() in ("1", "true", "yes")
            if not allow_insecure:
                raise ValueError(
                    "sslmode='disable' is not permitted in Ragify. Use 'require' or 'verify-full'. "
                    "To override in development environments, set ALLOW_INSECURE_DB=1."
                )

        # 2. SSRF validation & DNS pre-resolution
        resolved_ip, original_host = validate_and_resolve_host(host)

        # 3. Connect via resolved IP address (hostaddr) while keeping host for TLS SNI
        conn_params = {
            "dbname": database,
            "user": user,
            "password": password,
            "port": port,
            "sslmode": sslmode,
            "connect_timeout": 10,
        }
        # If host is an IP, pass host=resolved_ip; if hostname, pass host=original_host and hostaddr=resolved_ip
        if host == resolved_ip:
            conn_params["host"] = resolved_ip
        else:
            conn_params["host"] = original_host
            conn_params["hostaddr"] = resolved_ip

        if cfg.ca_cert and cfg.ca_cert.strip():
            ca_val = cfg.ca_cert.strip()
            if "-----BEGIN" in ca_val:
                import tempfile
                ca_dir = os.path.join(tempfile.gettempdir(), "locus_ca_certs")
                os.makedirs(ca_dir, exist_ok=True)
                cert_hash = hashlib.sha256(ca_val.encode("utf-8")).hexdigest()[:16]
                cert_path = os.path.join(ca_dir, f"ca_{cert_hash}.crt")
                if not os.path.exists(cert_path):
                    with open(cert_path, "w", encoding="utf-8") as cf:
                        cf.write(ca_val)
                conn_params["sslrootcert"] = cert_path
            else:
                conn_params["sslrootcert"] = ca_val

        return psycopg2.connect(**conn_params)

    def test_connection(
        self,
        config: Dict[str, Any],
        credentials: Dict[str, Any],
    ) -> ConnectionTestResult:
        """
        Validate network reachability, SSRF safety, authentication,
        and least-privilege enforcement.
        """
        try:
            conn = self._get_connection(config, credentials)
        except SSRFSafetyError as e:
            return ConnectionTestResult(
                success=False,
                message=str(e),
                refusal_reason="SSRF_PROHIBITED",
            )
        except ValueError as e:
            return ConnectionTestResult(
                success=False,
                message=str(e),
                refusal_reason="INSECURE_CONFIGURATION",
            )
        except psycopg2.OperationalError as e:
            return ConnectionTestResult(
                success=False,
                message=f"Database connection failed: {e}",
                refusal_reason="CONNECTION_FAILED",
            )
        except Exception as e:
            return ConnectionTestResult(
                success=False,
                message=f"Unexpected connection error: {e}",
                refusal_reason="UNKNOWN_ERROR",
            )

        try:
            # Check administrative flags & write grants
            check_connection_privileges(conn)

            # Get server version
            cur = conn.cursor()
            cur.execute("SELECT version();")
            ver_row = cur.fetchone()
            server_version = ver_row[0] if ver_row else "PostgreSQL"
            cur.close()
            conn.close()

            discovered = []
            try:
                cat = self.discover(config, credentials)
                discovered = cat.tables
            except Exception as disc_err:
                logger.warning("Table discovery during connection test failed: %s", disc_err)

            return ConnectionTestResult(
                success=True,
                message="Connected successfully with least-privilege read-only permissions.",
                server_version=server_version,
                discovered_tables=discovered,
            )
        except PrivilegeRefusalError as e:
            conn.close()
            return ConnectionTestResult(
                success=False,
                message=e.message,
                refusal_reason="PRIVILEGE_VIOLATION",
                remediation_snippet=e.remediation_snippet,
                remediation_sql=e.remediation_snippet,
            )
        except Exception as e:
            conn.close()
            return ConnectionTestResult(
                success=False,
                message=f"Privilege check failed: {e}",
                refusal_reason="CHECK_ERROR",
            )

    def discover(
        self,
        config: Dict[str, Any],
        credentials: Dict[str, Any],
    ) -> CatalogDiscoveryResult:
        """
        Discover tables, columns, primary keys, and flag sensitive columns.
        """
        conn = self._get_connection(config, credentials)
        cur = conn.cursor(cursor_factory=RealDictCursor)

        # 1. Fetch readable tables and views (exclude system/Supabase internal schemas)
        cur.execute("""
            SELECT table_schema, table_name, table_type
            FROM information_schema.tables
            WHERE table_schema NOT IN (
                'pg_catalog', 'information_schema', 'pg_toast',
                'extensions', 'auth', 'storage', 'realtime', 'vault',
                'pgsodium', 'pgsodium_masks', 'supabase_functions',
                'supabase_migrations', 'graphql', 'graphql_public',
                'pgbouncer', 'net', '_realtime', '_analytics', 'cron'
            )
              AND has_schema_privilege(table_schema, 'USAGE')
              AND has_table_privilege(format('%I.%I', table_schema, table_name), 'SELECT')
            ORDER BY table_schema, table_name;
        """)
        raw_tables = cur.fetchall()

        # 2. Fetch primary keys using pg_constraint (reliable across non-owner roles)
        cur.execute("""
            SELECT
                n.nspname AS table_schema,
                c.relname AS table_name,
                a.attname AS column_name
            FROM pg_constraint con
            JOIN pg_class c ON c.oid = con.conrelid
            JOIN pg_namespace n ON n.oid = c.relnamespace
            JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = ANY(con.conkey)
            WHERE con.contype = 'p'
              AND n.nspname NOT IN ('pg_catalog', 'information_schema')
            ORDER BY n.nspname, c.relname, array_position(con.conkey, a.attnum);
        """)
        pk_rows = cur.fetchall()
        pks_by_table: Dict[str, List[str]] = {}
        for r in pk_rows:
            key = f"{r['table_schema']}.{r['table_name']}"
            pks_by_table.setdefault(key, []).append(r["column_name"])

        # 3. Fetch column definitions
        cur.execute("""
            SELECT
                table_schema,
                table_name,
                column_name,
                data_type,
                is_nullable
            FROM information_schema.columns
            WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
            ORDER BY table_schema, table_name, ordinal_position;
        """)
        col_rows = cur.fetchall()
        cols_by_table: Dict[str, List[ColumnMetadata]] = {}
        for r in col_rows:
            key = f"{r['table_schema']}.{r['table_name']}"
            col_name = r["column_name"]
            is_pk = col_name in pks_by_table.get(key, [])
            is_sensitive = bool(SENSITIVE_COLUMN_PATTERN.search(col_name))

            col_meta = ColumnMetadata(
                name=col_name,
                data_type=r["data_type"],
                is_primary_key=is_pk,
                is_nullable=r["is_nullable"] == "YES",
                is_excluded=is_sensitive,
                exclusion_reason="sensitive_pattern" if is_sensitive else None,
            )
            cols_by_table.setdefault(key, []).append(col_meta)

        # 4. Fetch row estimates from pg_class
        cur.execute("""
            SELECT n.nspname as table_schema, c.relname as table_name, c.reltuples::bigint as estimated_rows
            FROM pg_class c
            JOIN pg_namespace n ON n.oid = c.relnamespace
            WHERE n.nspname NOT IN ('pg_catalog', 'information_schema')
              AND c.relkind IN ('r', 'v', 'm');
        """)
        est_rows = cur.fetchall()
        estimates = {f"{r['table_schema']}.{r['table_name']}": max(0, r["estimated_rows"]) for r in est_rows}

        cur.close()
        conn.close()

        result_tables: List[TableMetadata] = []
        for t in raw_tables:
            full_name = f"{t['table_schema']}.{t['table_name']}"
            table_cols = cols_by_table.get(full_name, [])
            table_pks = pks_by_table.get(full_name, [])
            est_count = estimates.get(full_name, 0)

            result_tables.append(TableMetadata(
                schema_name=t["table_schema"],
                table_name=t["table_name"],
                full_name=full_name,
                estimated_rows=est_count,
                columns=table_cols,
                primary_keys=table_pks,
            ))

        return CatalogDiscoveryResult(
            tables=result_tables,
            total_tables=len(result_tables),
        )

    def fetch_table(
        self,
        config: Dict[str, Any],
        credentials: Dict[str, Any],
        table_name: str,
        chunk_size: int = 500,
        limit: Optional[int] = None,
    ) -> Iterator[List[CanonicalRow]]:
        """
        Stream table records in chunks using a server-side cursor under a read-only transaction.
        Columns matching sensitive patterns are omitted from the payload.
        """
        cfg = self.validate_config(config)
        conn = self._get_connection(config, credentials)
        conn.set_session(readonly=True, autocommit=False)

        schema = "public"
        table = table_name
        if "." in table_name:
            schema, table = table_name.split(".", 1)

        # 1. Discover primary keys and columns for this table
        discovery = self.discover(config, credentials)
        target_meta = next(
            (t for t in discovery.tables if t.table_name == table and t.schema_name == schema),
            None,
        )
        if not target_meta:
            conn.close()
            raise ValueError(f"Table '{schema}.{table}' not found in database catalog.")

        # Identify included columns (exclude sensitive columns)
        included_columns = [c.name for c in target_meta.columns if not c.is_excluded]
        if not included_columns:
            conn.close()
            raise ValueError(f"Table '{schema}.{table}' has no non-sensitive columns available for sync.")

        primary_keys = target_meta.primary_keys

        # Prepare select statement with escaped quoted identifiers
        def _quote_ident(ident: str) -> str:
            return '"' + ident.replace('"', '""') + '"'

        col_list_str = ", ".join([_quote_ident(c) for c in included_columns])
        query = f"SELECT {col_list_str} FROM {_quote_ident(schema)}.{_quote_ident(table)}"
        if limit:
            query += f" LIMIT {int(limit)}"

        cursor_name = f"locus_sync_cursor_{hashlib.md5(f'{schema}.{table}'.encode(), usedforsecurity=False).hexdigest()[:8]}"
        cur = conn.cursor(name=cursor_name, cursor_factory=RealDictCursor)
        cur.itersize = chunk_size
        cur.execute(query)

        total_fetched = 0
        max_allowed = cfg.max_rows_per_table

        try:
            while True:
                rows = cur.fetchmany(chunk_size)
                if not rows:
                    break

                canonical_chunk: List[CanonicalRow] = []
                for row_idx, r in enumerate(rows):
                    total_fetched += 1
                    if total_fetched > max_allowed:
                        raise ValueError(
                            f"Table '{schema}.{table}' exceeded maximum row limit ({max_allowed}). "
                            "Sync aborted for safety. Increase max_rows_per_table in connector config."
                        )

                    # Ensure all values (e.g. datetime, Decimal, UUID) are JSON-serializable
                    row_dict = json.loads(json.dumps(dict(r), default=str))

                    # Determine record_key
                    if primary_keys:
                        record_key = ":".join(str(row_dict.get(pk, "")) for pk in primary_keys)
                    else:
                        record_key = str(total_fetched)

                    # Deterministic canonical row hash (SHA-256 of sorted JSON)
                    serialized = json.dumps(row_dict, sort_keys=True, default=str)
                    row_hash = hashlib.sha256(serialized.encode("utf-8")).hexdigest()

                    canonical_chunk.append(CanonicalRow(
                        record_key=record_key,
                        row_hash=row_hash,
                        data=row_dict,
                    ))

                yield canonical_chunk

        finally:
            cur.close()
            conn.rollback()
            conn.close()
