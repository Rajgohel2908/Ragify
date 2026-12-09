"""
scripts/setup_test_db.py — Create and initialize isolated ragstudio_test database.

Rules:
- The database name must end with '_test', otherwise refuse and exit.
- Connects to PostgreSQL, creates the test database if not exists.
- Enables required extensions (vector, pg_trgm).
- Initializes base tables and applies all migrations (002_phase2.sql through 006_phase6.sql).
"""

import os
import sys
import urllib.parse
from pathlib import Path
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT
from dotenv import load_dotenv

# Load backend/.env
# Load ONLY backend/.env (never the repository-root .env with production credentials).
_env_path = Path(__file__).resolve().parent.parent / ".env"
if _env_path.exists():
    load_dotenv(dotenv_path=_env_path)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db_test_guard import TestDatabaseConfigError, require_test_database_url, validate_test_database_url  # noqa: E402


def get_test_db_url() -> str:
    """Return the explicitly configured local ragstudio_test URL (no DATABASE_URL fallback)."""
    try:
        return require_test_database_url()
    except TestDatabaseConfigError as exc:
        print(f"[ERROR] {exc}")
        sys.exit(1)


def split_sql(sql: str) -> list:
    statements = []
    current = []
    for line in sql.splitlines():
        stripped = line.strip().lstrip("\ufeff")
        if stripped.startswith("--") and not current:
            continue
        current.append(line)
        if stripped.endswith(";"):
            stmt = "\n".join(current).strip()
            if stmt:
                statements.append(stmt)
            current = []
    return statements


def ensure_test_database(test_url: str = None) -> str:
    url = test_url or get_test_db_url()
    try:
        validate_test_database_url(url)
    except TestDatabaseConfigError as exc:
        print(f"[ERROR] {exc}")
        sys.exit(1)

    parsed = urllib.parse.urlparse(url)
    db_name = parsed.path.lstrip("/")

    host = parsed.hostname or "localhost"
    port = parsed.port or 5432
    user = parsed.username or "postgres"
    password = parsed.password or ""

    print(f"[SETUP_TEST_DB] Ensuring database '{db_name}' exists on {host}:{port}...")
    conn = psycopg2.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        dbname="postgres",
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    cur = conn.cursor()

    cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
    exists = cur.fetchone()
    if not exists:
        cur.execute(f"CREATE DATABASE {db_name};")
        print(f"[SETUP_TEST_DB] Created database '{db_name}'.")
    else:
        print(f"[SETUP_TEST_DB] Database '{db_name}' already exists.")

    cur.close()
    conn.close()

    # Connect to test db and ensure extensions + tables + migrations
    test_conn = psycopg2.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        dbname=db_name,
    )
    test_conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    test_cur = test_conn.cursor()

    try:
        test_cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
    except Exception as e:
        print(f"[WARN] vector extension warning: {e}")

    try:
        test_cur.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")
    except Exception as e:
        print(f"[WARN] pg_trgm extension warning: {e}")

    test_cur.close()
    test_conn.close()

    # Base ORM tables
    from sqlalchemy import create_engine
    backend_dir = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(backend_dir))
    from db import Base
    test_engine = create_engine(url)
    Base.metadata.create_all(bind=test_engine)

    # Apply all migrations
    test_conn = psycopg2.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        dbname=db_name,
    )
    test_conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    test_cur = test_conn.cursor()

    migrations_dir = backend_dir / "migrations"
    # Apply EVERY numbered migration in order (previously a hard-coded list that stopped at 016).
    migration_files = sorted(p.name for p in migrations_dir.glob("[0-9][0-9][0-9]_*.sql"))

    warnings_by_file = {}
    for fname in migration_files:
        sql = (migrations_dir / fname).read_text(encoding="utf-8-sig")
        for stmt in split_sql(sql):
            if stmt.strip():
                try:
                    test_cur.execute(stmt)
                except Exception as e:
                    warnings_by_file[fname] = warnings_by_file.get(fname, 0) + 1
                    # Only the first line of the server message; never statement parameters.
                    print(f"[WARN] Statement in {fname}: {str(e).splitlines()[0][:200]}")
        print(f"[SETUP_TEST_DB] Migration {fname} applied.")

    test_cur.close()
    test_conn.close()

    problems = verify_schema(url)
    latest = migration_files[-1] if migration_files else "<none>"
    print(f"[SETUP_TEST_DB] Latest migration applied: {latest} ({len(migration_files)} files, "
          f"{sum(warnings_by_file.values())} statement warnings)")
    if problems:
        for p in problems:
            print(f"[ERROR] Schema verification: {p}")
        sys.exit(2)

    print(f"[OK] Test database '{db_name}' ready; schema verified through {latest}.")
    return url


# Objects whose presence proves each late migration was applied. There is no
# schema_migrations table in this project, so verification is by catalog inspection.
REQUIRED_RLS_TABLES = (
    "files", "quality_reports", "sources", "documents", "records", "source_versions",  # 013
    "spaces", "space_sources", "api_keys",                                             # 014
    "chat_threads", "chat_messages",                                                   # 017
    "query_feedback", "semantic_cache", "tenant_webhooks",                             # 018
)


def verify_schema(url: str) -> list:
    """Return a list of human-readable problems; empty list means the schema is complete."""
    parsed = urllib.parse.urlparse(url)
    conn = psycopg2.connect(
        host=parsed.hostname or "localhost", port=parsed.port or 5432,
        user=parsed.username or "postgres", password=parsed.password or "",
        dbname=parsed.path.lstrip("/"),
    )
    problems = []
    try:
        cur = conn.cursor()
        cur.execute("SELECT current_database()")
        if cur.fetchone()[0] != "ragstudio_test":
            problems.append("connected database is not ragstudio_test")
        cur.execute(
            "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relname = ANY(%s)",
            (list(REQUIRED_RLS_TABLES),),
        )
        found = {r[0]: (r[1], r[2]) for r in cur.fetchall()}
        for t in REQUIRED_RLS_TABLES:
            if t not in found:
                problems.append(f"table '{t}' missing")
            elif not found[t][0]:
                problems.append(f"row level security not enabled on '{t}'")
        cur.execute("SELECT rolbypassrls FROM pg_roles WHERE rolname = 'locus_app'")
        row = cur.fetchone()
        if row is None:
            problems.append("role 'locus_app' missing (required for RLS isolation tests)")
        elif row[0]:
            problems.append("role 'locus_app' has BYPASSRLS")
        if row is not None:
            cur.execute("SELECT has_table_privilege('locus_app', 'documents', 'SELECT')")
            if not cur.fetchone()[0]:
                problems.append("role 'locus_app' lacks SELECT on documents")
    finally:
        conn.close()
    return problems


if __name__ == "__main__":
    ensure_test_database()

