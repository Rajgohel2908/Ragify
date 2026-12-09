"""
Phase 0 — pytest must never be able to reach a production database.

These tests need no database connection: they validate URLs and the effective
process configuration only.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from db_test_guard import TestDatabaseConfigError, validate_test_database_url

BACKEND_DIR = Path(__file__).resolve().parent.parent
GOOD = "postgresql+psycopg2://postgres:pw@localhost:5432/ragstudio_test"


@pytest.mark.parametrize("url", [
    GOOD,
    "postgresql://postgres@127.0.0.1:5432/ragstudio_test",
    "postgresql://postgres@[::1]:5432/ragstudio_test",
    "postgres://postgres@localhost/ragstudio_test",
])
def test_accepts_local_ragstudio_test(url):
    assert validate_test_database_url(url, environ={}) == url


@pytest.mark.parametrize("url, fragment", [
    (None, "not set"),
    ("", "not set"),
    ("   ", "not set"),
    # production Supabase pooler and direct hosts
    ("postgresql://postgres.abc:pw@aws-0-ap-southeast-1.pooler.supabase.com:5432/ragstudio_test", "hosted/production"),
    ("postgresql://postgres:pw@db.abcdefgh.supabase.co:5432/ragstudio_test", "hosted/production"),
    ("postgresql://postgres.abc:pw@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres", "hosted/production"),
    ("postgresql://u:pw@dpg-xyz.oregon-postgres.render.com/ragstudio_test", "hosted/production"),
    # non-loopback hosts
    ("postgresql://postgres:pw@10.0.0.5:5432/ragstudio_test", "host must be localhost"),
    ("postgresql://postgres:pw@db.example.com:5432/ragstudio_test", "host must be localhost"),
    ("postgresql:///ragstudio_test", "host must be localhost"),
    # wrong database names
    ("postgresql://postgres:pw@localhost:5432/postgres", "must be 'ragstudio_test'"),
    ("postgresql://postgres:pw@localhost:5432/ragstudio", "must be 'ragstudio_test'"),
    ("postgresql://postgres:pw@localhost:5432/other_test", "must be 'ragstudio_test'"),
    # connection-target overrides
    ("postgresql://postgres:pw@localhost:5432/ragstudio_test?host=evil.example.com", "override"),
    ("postgresql://postgres:pw@localhost:5432/ragstudio_test?hostaddr=10.1.1.1", "override"),
    ("postgresql://postgres:pw@localhost:5432/ragstudio_test?service=prod", "override"),
    ("postgresql://postgres:pw@localhost:5432,10.0.0.5:5432/ragstudio_test", "multiple hosts"),
    # non-postgres schemes
    ("sqlite:///ragstudio_test", "PostgreSQL scheme"),
    ("mysql://root@localhost/ragstudio_test", "PostgreSQL scheme"),
])
def test_rejects_unsafe_urls(url, fragment):
    with pytest.raises(TestDatabaseConfigError) as exc:
        validate_test_database_url(url, environ={})
    assert fragment in str(exc.value)


@pytest.mark.parametrize("env_key", ["PGHOSTADDR", "PGSERVICE", "PGSERVICEFILE"])
def test_rejects_libpq_redirect_env(env_key):
    with pytest.raises(TestDatabaseConfigError, match=env_key):
        validate_test_database_url(GOOD, environ={env_key: "x"})


def test_error_messages_never_contain_password():
    secret = "S3cr3t-Pa55"
    url = f"postgresql://postgres.abc:{secret}@aws-0-ap-southeast-1.pooler.supabase.com:5432/ragstudio_test"
    with pytest.raises(TestDatabaseConfigError) as exc:
        validate_test_database_url(url, environ={})
    assert secret not in str(exc.value)


def test_effective_process_config_is_local_test_db():
    """The running pytest process itself only knows the local test DB."""
    import config
    import db as db_mod

    assert os.environ["DATABASE_URL"] == os.environ["TEST_DATABASE_URL"]
    url = db_mod.engine.url
    assert url.host in ("localhost", "127.0.0.1", "::1")
    assert url.database == "ragstudio_test"
    assert "supabase" not in str(url.host or "")
    # production object storage disabled
    assert config.SUPABASE_URL == ""
    from storage import is_supabase_storage_configured
    assert is_supabase_storage_configured() is False


def _run_pytest_with_env(overrides: dict, remove: tuple = ()) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k not in remove}
    env.update(overrides)
    return subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
         "tests/test_db_guard.py"],
        cwd=str(BACKEND_DIR), env=env, capture_output=True, text=True, timeout=120,
    )


def test_pytest_refuses_without_test_database_url():
    """Even with a production DATABASE_URL present, pytest must not fall back to it."""
    proc = _run_pytest_with_env(
        {"DATABASE_URL": "postgresql://postgres.abc:pw@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"},
        remove=("TEST_DATABASE_URL",),
    )
    assert proc.returncode != 0
    out = proc.stdout + proc.stderr
    assert "Refusing to run tests" in out
    assert "TEST_DATABASE_URL is not set" in out


def test_pytest_refuses_production_test_database_url():
    proc = _run_pytest_with_env({
        "TEST_DATABASE_URL": "postgresql://postgres.abc:pw@aws-0-ap-southeast-1.pooler.supabase.com:5432/ragstudio_test",
    })
    assert proc.returncode != 0
    assert "Refusing to run tests" in proc.stdout + proc.stderr


PROD_LIKE_URL = "postgresql://postgres.abc:pw@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres"


def test_db_module_refuses_production_url_when_pytest_loaded():
    """Defence in depth: db.py itself rejects non-local URLs whenever pytest is imported."""
    env = {k: v for k, v in os.environ.items() if k != "TEST_DATABASE_URL"}
    env["DATABASE_URL"] = PROD_LIKE_URL
    proc = subprocess.run(
        [sys.executable, "-c", "import pytest, sys; sys.path.insert(0, '.'); import db"],
        cwd=str(BACKEND_DIR), env=env, capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode != 0
    assert "TestDatabaseConfigError" in proc.stderr
    assert "pw@" not in proc.stderr


def test_noconftest_cannot_reach_production():
    """`pytest --noconftest` skips both conftest guards; importing db must still refuse."""
    env = {k: v for k, v in os.environ.items() if k != "TEST_DATABASE_URL"}
    env["DATABASE_URL"] = PROD_LIKE_URL
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "--noconftest", "-q", "-p", "no:cacheprovider",
         "tests/test_upload_integrity.py::test_detect_encoding_empty"],
        cwd=str(BACKEND_DIR), env={**env, "PYTHONPATH": str(BACKEND_DIR)},
        capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode != 0
    assert "TestDatabaseConfigError" in proc.stdout + proc.stderr
