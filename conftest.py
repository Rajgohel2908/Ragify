# Root conftest.py for Ragify
# Ensures all test runs point DATABASE_URL exclusively to an explicitly configured,
# LOCAL ragstudio_test database. There is no fallback derived from DATABASE_URL.

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

backend_dir = Path(__file__).resolve().parent / "backend"
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

# Application modules never load .env files under pytest (see backend/env_loading.py).
os.environ["RAGIFY_DISABLE_DOTENV"] = "1"

# Load ONLY backend/.env, never the repository-root .env (production credentials).
env_file = backend_dir / ".env"
if env_file.exists():
    load_dotenv(dotenv_path=env_file)

import pytest  # noqa: E402
from db_test_guard import (  # noqa: E402
    TestDatabaseConfigError,
    require_test_database_url,
    scrub_test_environment,
)

try:
    test_db_url = require_test_database_url()
except TestDatabaseConfigError as _exc:
    raise pytest.UsageError(f"Refusing to run tests: {_exc}") from None

os.environ["DATABASE_URL"] = test_db_url
os.environ["TEST_DATABASE_URL"] = test_db_url
os.environ["WARMUP_MODELS"] = "0"
scrub_test_environment()  # no Supabase / API / vault credentials in tests

from sqlalchemy import create_engine, text

@pytest.fixture(scope="session", autouse=True)
def ensure_default_tenant(request):
    """Ensure default tenant id=1 exists in the test database when PostgreSQL tests run."""
    if not any(item.get_closest_marker("pg") for item in request.session.items):
        return  # no @pytest.mark.pg tests selected: do not open a database connection
    engine = create_engine(test_db_url)
    with engine.connect() as conn:
        conn.execute(text("INSERT INTO tenants (id, name, slug, plan, status, limits, created_at) VALUES (1, 'Default Workspace', 'default-workspace', 'free', 'active', '{}'::jsonb, NOW()) ON CONFLICT (id) DO NOTHING;"))
        conn.commit()
