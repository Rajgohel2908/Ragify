# Root conftest.py for Ragify
# Ensures all test runs point DATABASE_URL exclusively to TEST_DATABASE_URL (ragstudio_test)

import os
import sys
import urllib.parse
from pathlib import Path
from dotenv import load_dotenv

backend_dir = Path(__file__).resolve().parent / "backend"
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

env_file = backend_dir / ".env"
if env_file.exists():
    load_dotenv(dotenv_path=env_file)

dev_url = os.getenv("DATABASE_URL", "postgresql+psycopg2://postgres:raj1818@localhost:8887/ragstudio")
parsed = urllib.parse.urlparse(dev_url)
test_db_url = os.getenv("TEST_DATABASE_URL", urllib.parse.urlunparse(parsed._replace(path="/ragstudio_test")))

os.environ["DATABASE_URL"] = test_db_url
os.environ["TEST_DATABASE_URL"] = test_db_url
os.environ["WARMUP_MODELS"] = "0"

import pytest
from sqlalchemy import create_engine, text

@pytest.fixture(scope="session", autouse=True)
def ensure_default_tenant():
    """Ensure default tenant id=1 exists in test database for all test fixtures."""
    engine = create_engine(test_db_url)
    with engine.connect() as conn:
        conn.execute(text("INSERT INTO tenants (id, name, slug, plan, status, limits, created_at) VALUES (1, 'Default Workspace', 'default-workspace', 'free', 'active', '{}'::jsonb, NOW()) ON CONFLICT (id) DO NOTHING;"))
        conn.commit()
