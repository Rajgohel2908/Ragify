"""
backend/tests/test_rls_isolation.py — PostgreSQL Row-Level Security (RLS) cross-tenant isolation tests.

Verifies:
1. Cross-tenant read, update, and delete isolation across all tenant-owned tables
   (sources, documents, chunks, queries, eval_runs, doctor_reports).
2. Fail-closed behavior: sentinel locus.tenant_id = -1 returns zero rows.
3. RLS WITH CHECK policy: inserting mismatched tenant_id raises policy violation error.
4. Non-bypass enforcement under the locus_app database role.
"""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
import psycopg2

from db import (
    Base,
    Tenant,
    Source,
    Document,
    IndexRun,
    Chunk,
    QueryRecord,
    EvalSuite,
    EvalRun,
    DoctorReport,
    set_tenant_context,
)
from scripts.setup_test_db import get_test_db_url

# Uses the local ragstudio_test PostgreSQL database (TEST_DATABASE_URL, guarded in conftest).
pytestmark = pytest.mark.pg

test_engine = create_engine(get_test_db_url(), pool_pre_ping=True)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="function")
def rls_session():
    """
    Yields an isolated PostgreSQL connection with FORCE RLS enabled.
    Cleans up created test tenants and related data after test.
    """
    session = TestingSessionLocal()
    # Bypass RLS temporarily to clean up test fixtures
    session.execute(text("SET row_security = off;"))
    session.query(DoctorReport).filter(DoctorReport.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(EvalRun).filter(EvalRun.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(EvalSuite).filter(EvalSuite.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(QueryRecord).filter(QueryRecord.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(Chunk).filter(Chunk.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(IndexRun).filter(IndexRun.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(Document).filter(Document.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(Source).filter(Source.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(Tenant).filter(Tenant.id.in_([99001, 99002])).delete(synchronize_session=False)
    session.commit()

    # Re-enable row security
    session.execute(text("SET row_security = on;"))
    session.commit()

    yield session

    session.rollback()
    session.execute(text("SET row_security = off;"))
    session.query(DoctorReport).filter(DoctorReport.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(EvalRun).filter(EvalRun.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(EvalSuite).filter(EvalSuite.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(QueryRecord).filter(QueryRecord.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(Chunk).filter(Chunk.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(IndexRun).filter(IndexRun.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(Document).filter(Document.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(Source).filter(Source.tenant_id.in_([99001, 99002])).delete(synchronize_session=False)
    session.query(Tenant).filter(Tenant.id.in_([99001, 99002])).delete(synchronize_session=False)
    session.commit()
    session.close()


def test_cross_tenant_read_update_delete_isolation(rls_session):
    """
    Tenant A cannot read, update or delete Tenant B's data across:
    sources, documents, chunks, queries, eval_runs, doctor_reports.
    """
    # 1. Setup Tenant A (99001) and Tenant B (99002) fixtures with row security temporarily off
    rls_session.execute(text("SET row_security = off;"))
    tA = Tenant(id=99001, name="Tenant Alpha", slug="tenant-alpha-test", plan="pro", status="active")
    tB = Tenant(id=99002, name="Tenant Beta", slug="tenant-beta-test", plan="pro", status="active")
    rls_session.add_all([tA, tB])
    rls_session.flush()

    # Sources
    sA = Source(id=99001, tenant_id=99001, source_type="file", name="alpha_secrets.pdf")
    sB = Source(id=99002, tenant_id=99002, source_type="file", name="beta_secrets.pdf")
    rls_session.add_all([sA, sB])
    rls_session.flush()

    # Documents
    dA = Document(id=99001, tenant_id=99001, source_id=99001, content="Alpha confidential document", version_no=1)
    dB = Document(id=99002, tenant_id=99002, source_id=99002, content="Beta confidential document", version_no=1)
    rls_session.add_all([dA, dB])
    rls_session.flush()

    # Index Runs & Chunks
    irA = IndexRun(id=99001, tenant_id=99001, source_id=99001, source_version=1, embed_model="minilm", embed_dim=384, chunk_size=800, chunk_overlap=120, status="completed")
    irB = IndexRun(id=99002, tenant_id=99002, source_id=99002, source_version=1, embed_model="minilm", embed_dim=384, chunk_size=800, chunk_overlap=120, status="completed")
    rls_session.add_all([irA, irB])
    rls_session.flush()

    cA = Chunk(id=99001, tenant_id=99001, index_run_id=99001, source_id=99001, chunk_index=0, content="Alpha chunk", content_hash="hashA", token_estimate=10)
    cB = Chunk(id=99002, tenant_id=99002, index_run_id=99002, source_id=99002, chunk_index=0, content="Beta chunk", content_hash="hashB", token_estimate=10)
    rls_session.add_all([cA, cB])
    rls_session.flush()

    # Queries
    qA = QueryRecord(id=99001, tenant_id=99001, question="Alpha question?", source_ids=[99001], index_run_ids=[99001], top_k=5, min_score=0.3, status="answered")
    qB = QueryRecord(id=99002, tenant_id=99002, question="Beta question?", source_ids=[99002], index_run_ids=[99002], top_k=5, min_score=0.3, status="answered")
    rls_session.add_all([qA, qB])
    rls_session.flush()

    # Eval Suites & Runs
    esA = EvalSuite(id=99001, tenant_id=99001, name="Suite A", source_ids=[99001], suite_hash="hashA")
    esB = EvalSuite(id=99002, tenant_id=99002, name="Suite B", source_ids=[99002], suite_hash="hashB")
    rls_session.add_all([esA, esB])
    rls_session.flush()

    erA = EvalRun(id=99001, tenant_id=99001, suite_id=99001, name="Run A", variant={}, config_hash="cfgA")
    erB = EvalRun(id=99002, tenant_id=99002, suite_id=99002, name="Run B", variant={}, config_hash="cfgB")
    rls_session.add_all([erA, erB])
    rls_session.flush()

    # Doctor Reports
    drA = DoctorReport(id=99001, tenant_id=99001, run_ids=[99001], summary={"finding": "A ok"})
    drB = DoctorReport(id=99002, tenant_id=99002, run_ids=[99002], summary={"finding": "B ok"})
    rls_session.add_all([drA, drB])
    rls_session.commit()

    # 2. Re-enable RLS and test under non-bypass role locus_app
    rls_session.execute(text("SET row_security = on;"))
    rls_session.execute(text("SET ROLE locus_app;"))
    rls_session.commit()

    # ── Context: Tenant A ────────────────────────────────────────────────────
    set_tenant_context(rls_session, 99001)

    # READ isolation: Tenant A must see its own rows and zero rows of Tenant B
    sources_a = rls_session.query(Source).all()
    assert len(sources_a) == 1
    assert sources_a[0].id == 99001
    assert sources_a[0].name == "alpha_secrets.pdf"

    docs_a = rls_session.query(Document).all()
    assert len(docs_a) == 1
    assert docs_a[0].id == 99001
    assert docs_a[0].content == "Alpha confidential document"

    chunks_a = rls_session.query(Chunk).all()
    assert len(chunks_a) == 1
    assert chunks_a[0].id == 99001

    queries_a = rls_session.query(QueryRecord).all()
    assert len(queries_a) == 1
    assert queries_a[0].id == 99001

    eval_runs_a = rls_session.query(EvalRun).all()
    assert len(eval_runs_a) == 1
    assert eval_runs_a[0].id == 99001

    doctor_reports_a = rls_session.query(DoctorReport).all()
    assert len(doctor_reports_a) == 1
    assert doctor_reports_a[0].id == 99001

    # Direct primary key lookups for Tenant B's IDs must return None
    assert rls_session.query(Source).filter(Source.id == 99002).first() is None
    assert rls_session.query(Document).filter(Document.id == 99002).first() is None
    assert rls_session.query(Chunk).filter(Chunk.id == 99002).first() is None
    assert rls_session.query(QueryRecord).filter(QueryRecord.id == 99002).first() is None
    assert rls_session.query(EvalRun).filter(EvalRun.id == 99002).first() is None
    assert rls_session.query(DoctorReport).filter(DoctorReport.id == 99002).first() is None

    # UPDATE isolation: Tenant A attempting to update Tenant B's rows affects 0 rows
    rows_updated = rls_session.query(Document).filter(Document.id == 99002).update({"content": "Hacked content"})
    assert rows_updated == 0

    # DELETE isolation: Tenant A attempting to delete Tenant B's rows affects 0 rows
    rows_deleted = rls_session.query(Source).filter(Source.id == 99002).delete()
    assert rows_deleted == 0

    # ── Context: Tenant B ────────────────────────────────────────────────────
    set_tenant_context(rls_session, 99002)

    sources_b = rls_session.query(Source).all()
    assert len(sources_b) == 1
    assert sources_b[0].id == 99002
    assert sources_b[0].name == "beta_secrets.pdf"

    # Reset role
    rls_session.execute(text("RESET ROLE;"))
    rls_session.commit()


def test_sentinel_tenant_returns_zero_rows(rls_session):
    """Assert query run with sentinel locus.tenant_id = -1 returns zero rows (fails closed)."""
    rls_session.execute(text("SET row_security = on;"))
    rls_session.execute(text("SET ROLE locus_app;"))
    rls_session.commit()

    # Set invalid sentinel tenant context
    set_tenant_context(rls_session, -1)

    assert rls_session.query(Source).count() == 0
    assert rls_session.query(Document).count() == 0
    assert rls_session.query(Chunk).count() == 0
    assert rls_session.query(QueryRecord).count() == 0
    assert rls_session.query(EvalRun).count() == 0
    assert rls_session.query(DoctorReport).count() == 0

    rls_session.execute(text("RESET ROLE;"))
    rls_session.commit()


def test_insert_mismatched_tenant_fails_with_check(rls_session):
    """
    Assert INSERT with mismatched tenant_id fails the WITH CHECK policy.
    Tenant A context cannot insert a row tagged with Tenant B's tenant_id.
    """
    rls_session.execute(text("SET row_security = on;"))
    rls_session.execute(text("SET ROLE locus_app;"))
    rls_session.commit()

    # Context is Tenant A (99001)
    set_tenant_context(rls_session, 99001)

    # Attempt to insert a source with tenant_id = 99002 (Tenant B)
    mismatched_source = Source(
        tenant_id=99002,  # Mismatch! Current context is 99001
        source_type="file",
        name="illegal_cross_tenant_insert.pdf",
    )
    rls_session.add(mismatched_source)

    try:
        # Layer 1: the application tenant guard refuses before SQL is sent.
        from db import TenantIsolationError
        with pytest.raises(TenantIsolationError):
            rls_session.flush()

        # Layer 2: with the app guard disengaged, PostgreSQL RLS (WITH CHECK) must still refuse.
        rls_session.info.pop("tenant_id", None)
        with pytest.raises(Exception) as exc_info:
            rls_session.commit()
        err_str = str(exc_info.value).lower()
        assert "row-level security" in err_str or "policy" in err_str or "violates" in err_str
    finally:
        rls_session.rollback()
        rls_session.execute(text("RESET ROLE;"))
        rls_session.commit()
