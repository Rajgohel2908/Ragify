"""
db_test_guard.py — Fail-closed validation of the database URL used by pytest
and by scripts/setup_test_db.py.

Rules (all must hold, otherwise TestDatabaseConfigError is raised):
  - TEST_DATABASE_URL must be set explicitly. There is no fallback derived
    from DATABASE_URL (that fallback once pointed tests at the production host).
  - Scheme must be PostgreSQL.
  - Host must be a loopback address (localhost / 127.0.0.1 / ::1).
  - Known hosted-database domains (Supabase, Render, Neon, AWS RDS) are rejected
    outright, even if somehow combined with a loopback name.
  - Database name must be exactly 'ragstudio_test'.
  - No libpq connection overrides that could redirect the connection elsewhere
    (?host=, ?hostaddr=, ?service=, multi-host netlocs, PGHOSTADDR/PGSERVICE env).

Error messages never include passwords.
"""

from __future__ import annotations

import os
import urllib.parse
from typing import Mapping, Optional

REQUIRED_TEST_DB_NAME = "ragstudio_test"
LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
FORBIDDEN_HOST_MARKERS = (
    "supabase.co",
    "supabase.com",
    "pooler.supabase",
    "render.com",
    "neon.tech",
    "rds.amazonaws.com",
)
ALLOWED_SCHEMES = frozenset({"postgresql", "postgresql+psycopg2", "postgres"})
FORBIDDEN_QUERY_KEYS = frozenset({"host", "hostaddr", "service", "servicefile"})
FORBIDDEN_ENV_KEYS = ("PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE")


class TestDatabaseConfigError(RuntimeError):
    """Raised when the test database configuration could reach a non-local database."""

    __test__ = False  # keep pytest from collecting this class


def _redact(url: str) -> str:
    try:
        p = urllib.parse.urlsplit(url)
        host = p.hostname or ""
        port = f":{p.port}" if p.port else ""
        user = f"{p.username}@" if p.username else ""
        return f"{p.scheme}://{user}{host}{port}{p.path}"
    except Exception:
        return "<unparseable url>"


def validate_test_database_url(
    url: Optional[str],
    environ: Optional[Mapping[str, str]] = None,
) -> str:
    """Return the URL unchanged if it is a safe local ragstudio_test URL; raise otherwise."""
    env = os.environ if environ is None else environ

    if not url or not url.strip():
        raise TestDatabaseConfigError(
            "TEST_DATABASE_URL is not set. Set it explicitly to a LOCAL database, e.g. "
            "postgresql+psycopg2://postgres:<password>@localhost:5432/ragstudio_test. "
            "Pytest no longer derives a test URL from DATABASE_URL."
        )
    url = url.strip()

    try:
        parsed = urllib.parse.urlsplit(url)
    except ValueError as exc:
        raise TestDatabaseConfigError(f"TEST_DATABASE_URL is not a valid URL: {exc}") from None

    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise TestDatabaseConfigError(
            f"TEST_DATABASE_URL must use a PostgreSQL scheme, got '{parsed.scheme}'."
        )

    hostpart = parsed.netloc.rsplit("@", 1)[-1]
    if "," in hostpart:
        raise TestDatabaseConfigError("TEST_DATABASE_URL must not list multiple hosts.")

    try:
        parsed.port  # raises ValueError on a malformed port
    except ValueError as exc:
        raise TestDatabaseConfigError(f"TEST_DATABASE_URL is not a valid URL: {exc}") from None

    host = (parsed.hostname or "").lower()
    if any(marker in url.lower() for marker in FORBIDDEN_HOST_MARKERS):
        raise TestDatabaseConfigError(
            f"TEST_DATABASE_URL points at a hosted/production database ({_redact(url)}). Refusing."
        )
    if host not in LOOPBACK_HOSTS:
        raise TestDatabaseConfigError(
            f"TEST_DATABASE_URL host must be localhost/127.0.0.1/::1, got '{host or '<empty>'}'."
        )

    query_keys = {k.lower() for k in urllib.parse.parse_qs(parsed.query, keep_blank_values=True)}
    bad_keys = query_keys & FORBIDDEN_QUERY_KEYS
    if bad_keys:
        raise TestDatabaseConfigError(
            f"TEST_DATABASE_URL must not override the connection target via {sorted(bad_keys)}."
        )

    for key in FORBIDDEN_ENV_KEYS:
        if env.get(key):
            raise TestDatabaseConfigError(
                f"Environment variable {key} is set and could redirect the test connection. Unset it."
            )

    dbname = parsed.path.lstrip("/")
    if dbname != REQUIRED_TEST_DB_NAME:
        raise TestDatabaseConfigError(
            f"TEST_DATABASE_URL database must be '{REQUIRED_TEST_DB_NAME}', got '{dbname or '<empty>'}'."
        )

    return url


def require_test_database_url(environ: Optional[Mapping[str, str]] = None) -> str:
    """Read TEST_DATABASE_URL from the environment and validate it."""
    env = os.environ if environ is None else environ
    return validate_test_database_url(env.get("TEST_DATABASE_URL"), env)


# ── Credential scrubbing for test processes ──────────────────────────────────
# Tests must never hold production credentials, whatever the developer's shell or
# backend/.env contains. Matching variables are set to "" rather than deleted: python-
# dotenv never overrides an existing variable, so a stray load_dotenv() anywhere in the
# process cannot repopulate them (the original conftest relied on the same rule).

import re as _re

# Any name containing one of these words is treated as a credential.
_SECRET_NAME = _re.compile(r"(KEY|SECRET|TOKEN|PASSWORD|PASSWD|CREDENTIAL|PRIVATE)", _re.IGNORECASE)
# Credential-bearing names that do not match the pattern above.
EXPLICIT_CREDENTIAL_VARS = frozenset({
    "SUPABASE_URL", "SUPABASE_BUCKET",
    "OPENAI_BASE_URL", "ANTHROPIC_BASE_URL", "OLLAMA_BASE_URL",
    "DEMO_DATABASE_URL", "PG_PASS", "PGPASS", "PGPASSFILE",
})
# Needed by the test run itself; validated separately.
TEST_ENV_ALLOWLIST = frozenset({"TEST_DATABASE_URL", "DATABASE_URL"})


def is_credential_var(name: str) -> bool:
    upper = name.upper()
    if upper in TEST_ENV_ALLOWLIST:
        return False
    return (
        upper in EXPLICIT_CREDENTIAL_VARS
        or upper.startswith("SUPABASE_")
        or bool(_SECRET_NAME.search(upper))
    )


# Always blanked, even when absent, so they can never be filled in later.
ALWAYS_BLANKED_VARS = (
    "SUPABASE_URL", "SUPABASE_SECRET_KEY", "SUPABASE_BUCKET", "SUPABASE_JWKS_URL",
    "SUPABASE_PUBLISHABLE_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY",
    "LOCUS_MASTER_KEYS", "RAGIFY_MFA_ENCRYPTION_KEY",
)


def scrub_test_environment(environ=None) -> list:
    """Blank every credential variable in `environ` (default os.environ). Returns their names."""
    env = os.environ if environ is None else environ
    names = sorted({k for k in list(env) if is_credential_var(k)} | set(ALWAYS_BLANKED_VARS))
    for key in names:
        env[key] = ""
    return names
