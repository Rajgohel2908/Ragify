# conftest.py - project-wide pytest configuration for Ragify backend.
# Ensures the project root is on sys.path for all tests.
# Enforces database isolation: all pytest runs must use TEST_DATABASE_URL (ending with _test).
# Redirects UPLOAD_DIR to a tmp_path so tests never write into the repo.

import os
import sys
from pathlib import Path
import pytest
from dotenv import load_dotenv

# Ensure backend directory is on sys.path
backend_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(backend_dir))

# Load ONLY backend/.env. Never walk up to the repository-root .env, which holds
# production credentials.
env_file = backend_dir / ".env"
if env_file.exists():
    load_dotenv(dotenv_path=env_file)

# ── Database Isolation (fail closed) ──────────────────────────────────────────
# TEST_DATABASE_URL must be set explicitly and point to a local ragstudio_test.
# There is intentionally no fallback derived from DATABASE_URL.
from db_test_guard import TestDatabaseConfigError, require_test_database_url  # noqa: E402

try:
    test_db_url = require_test_database_url()
except TestDatabaseConfigError as _exc:
    raise pytest.UsageError(f"Refusing to run tests: {_exc}") from None

# Force application code to point exclusively to the isolated test database.
# Set BEFORE any application module is imported: db.py calls load_dotenv(), which
# would otherwise pick up the root .env, but load_dotenv never overrides existing keys.
os.environ["DATABASE_URL"] = test_db_url

# Never let tests reach production object storage. Empty (not deleted) values
# stop load_dotenv from re-populating them from the root .env.
for _key in ("SUPABASE_URL", "SUPABASE_SECRET_KEY", "SUPABASE_BUCKET"):
    os.environ[_key] = ""


@pytest.fixture
def pg_session():
    """
    PostgreSQL session fixture for @pytest.mark.pg tests.
    Strictly points to TEST_DATABASE_URL ending in '_test'.
    Automatically cleans up any Source records created during the test.
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from db import Base, Source

    engine = create_engine(test_db_url)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    created_sources = []
    orig_add = session.add

    def tracking_add(obj):
        if isinstance(obj, Source):
            created_sources.append(obj)
        return orig_add(obj)

    session.add = tracking_add

    yield session

    session.rollback()
    for s in created_sources:
        try:
            session.query(Source).filter(Source.id == s.id).delete()
            session.commit()
        except Exception:
            session.rollback()
    session.close()
    engine.dispose()


@pytest.fixture
def db(request):
    """
    Unified database fixture for tests.
    If test is marked @pytest.mark.pg: dynamically requests pg_session (PostgreSQL ending with _test).
    Otherwise: uses in-memory SQLite with StaticPool and overrides get_db dependency in FastAPI.
    """
    from db import Base, get_db
    from main import app
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    if request.node.get_closest_marker("pg"):
        pg_sess = request.getfixturevalue("pg_session")

        def override_get_db():
            try:
                yield pg_sess
            finally:
                pass

        app.dependency_overrides[get_db] = override_get_db
        yield pg_sess
        app.dependency_overrides.clear()
    else:
        engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=engine)
        Session = sessionmaker(bind=engine)
        session = Session()

        def override_get_db():
            try:
                yield session
            finally:
                pass

        app.dependency_overrides[get_db] = override_get_db
        yield session
        session.rollback()
        session.close()
        engine.dispose()
        app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def _isolate_upload_dir(tmp_path, monkeypatch):
    """
    Redirect UPLOAD_DIR to a per-test temp directory so no test files
    are written into the repo uploads/ folder.
    Applies to every test automatically (autouse=True).
    """
    import main as _main_mod
    test_uploads = tmp_path / "uploads"
    test_uploads.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(_main_mod, "UPLOAD_DIR", test_uploads)
    yield test_uploads
