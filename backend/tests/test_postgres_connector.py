"""
backend/tests/test_postgres_connector.py — Stage B Tests for PostgreSQL Connector:
1. SSRF and DNS safety (rejects private/loopback/cloud metadata without dev flag)
2. Strict privilege enforcement:
   - Refuses client_superuser
   - Refuses client_writer
   - Accepts client_readonly
   - Includes least-privilege remediation snippet on refusal
3. Catalog discovery: sensitive columns (secret_notes, internal_token) default-excluded
4. Two-sync diff execution:
   - Sync 1: all rows added {added: 5, changed: 0, removed: 0, unchanged: 0}
   - Upstream modifications (+1 add, ~1 change, -1 delete)
   - Sync 2: {added: 1, changed: 1, removed: 1, unchanged: 3}
   - Upstream deleted row marked status='excluded'
   - Immutability of earlier version verified
"""

import os
import urllib.parse
import pytest
from sqlalchemy import text

from connectors.base import ConnectionTestResult
from connectors.postgres.connector import PostgresConnector
from connectors.postgres.safety import SSRFSafetyError, validate_and_resolve_host
from db import SessionLocal, Connector, Record, Source, SourceVersion
from vault.keys import encrypt_secret, MasterKeyRing, set_master_keyring
from scripts.make_client_db import setup_client_database, apply_stage2_modifications

# Mark all tests in this file as pg for pytest -m pg
pytestmark = pytest.mark.pg


def _client_db_port() -> int:
    return urllib.parse.urlparse(os.getenv("DATABASE_URL", "")).port or 8887


@pytest.fixture(scope="module", autouse=True)
def prepare_client_db():
    """Ensure client_test_db is freshly seeded before tests."""
    setup_client_database()


@pytest.fixture
def db_session():
    session = SessionLocal()
    try:
        session.execute(text("SELECT set_config('locus.tenant_id', '1', false)"))
        yield session
    finally:
        session.close()


@pytest.fixture(autouse=True)
def allow_internal_client_db(monkeypatch):
    """Enable dev override for connecting to local client_test_db and disable sslmode for localhost tests."""
    monkeypatch.setenv("ALLOW_PRIVATE_DB_HOSTS", "1")
    monkeypatch.setenv("ALLOW_INSECURE_DB", "1")


def test_ssrf_protection_rejects_internal_and_metadata_ips(monkeypatch):
    """Verify that SSRF validator refuses loopback, private RFC1918, and metadata IPs when flag is off."""
    monkeypatch.setenv("ALLOW_PRIVATE_DB_HOSTS", "0")

    # Loopback
    with pytest.raises(SSRFSafetyError, match="restricted local, private, or metadata network"):
        validate_and_resolve_host("127.0.0.1")

    # Cloud metadata IP
    with pytest.raises(SSRFSafetyError, match="restricted local, private, or metadata network"):
        validate_and_resolve_host("169.254.169.254")

    # RFC1918 Private range
    with pytest.raises(SSRFSafetyError, match="restricted local, private, or metadata network"):
        validate_and_resolve_host("10.0.0.5")


def test_privilege_refusal_for_superuser():
    """Ensure connector refuses roles with superuser privileges and returns remediation snippet."""
    connector = PostgresConnector()
    cfg = {
        "host": "localhost",
        "port": _client_db_port(),
        "database": "client_test_db",
        "user": "client_superuser",
        "sslmode": "disable",
    }
    creds = {"password": "SuperSecret123!"}

    result: ConnectionTestResult = connector.test_connection(cfg, creds)

    assert result.success is False
    assert result.refusal_reason == "PRIVILEGE_VIOLATION"
    assert "administrative privileges" in result.message
    assert "SUPERUSER" in result.message
    assert result.remediation_snippet is not None
    assert "CREATE ROLE ragify_reader" in result.remediation_snippet
    assert "GRANT SELECT ON ALL TABLES" in result.remediation_snippet


def test_privilege_refusal_for_writer():
    """Ensure connector refuses roles with write privileges (INSERT, UPDATE, DELETE)."""
    connector = PostgresConnector()
    cfg = {
        "host": "localhost",
        "port": _client_db_port(),
        "database": "client_test_db",
        "user": "client_writer",
        "sslmode": "disable",
    }
    creds = {"password": "WriterPass123!"}

    result: ConnectionTestResult = connector.test_connection(cfg, creds)

    assert result.success is False
    assert result.refusal_reason == "PRIVILEGE_VIOLATION"
    assert "write privileges on target tables" in result.message


def test_privilege_acceptance_for_readonly():
    """Ensure connector accepts least-privilege client_readonly role."""
    connector = PostgresConnector()
    cfg = {
        "host": "localhost",
        "port": _client_db_port(),
        "database": "client_test_db",
        "user": "client_readonly",
        "sslmode": "disable",
    }
    creds = {"password": "ReadOnlyPass123!"}

    result: ConnectionTestResult = connector.test_connection(cfg, creds)

    assert result.success is True
    assert "least-privilege read-only permissions" in result.message


def test_catalog_discovery_sensitive_column_exclusion():
    """Ensure discovery flags sensitive columns (secret_notes, internal_token) for exclusion."""
    connector = PostgresConnector()
    cfg = {
        "host": "localhost",
        "port": _client_db_port(),
        "database": "client_test_db",
        "user": "client_readonly",
        "sslmode": "disable",
    }
    creds = {"password": "ReadOnlyPass123!"}

    discovery = connector.discover(cfg, creds)
    assert discovery.total_tables >= 4

    staff_notes = next((t for t in discovery.tables if t.table_name == "staff_notes"), None)
    assert staff_notes is not None

    cols = {c.name: c for c in staff_notes.columns}
    assert cols["id"].is_excluded is False
    assert cols["note"].is_excluded is False
    assert cols["secret_notes"].is_excluded is True
    assert cols["secret_notes"].exclusion_reason == "sensitive_pattern"
    assert cols["internal_token"].is_excluded is True
    assert cols["internal_token"].exclusion_reason == "sensitive_pattern"


def test_two_sync_diff_and_immutability(db_session):
    """
    Test two consecutive syncs:
    1. First sync ingests all 5 customers -> {added: 5, changed: 0, removed: 0, unchanged: 0}
    2. Upstream modifications applied: +1 row added, ~1 row modified, -1 row deleted
    3. Second sync produces diff -> {added: 1, changed: 1, removed: 1, unchanged: 3}
    4. Upstream deleted row becomes status='excluded' in version 2
    5. Version 1 remains completely immutable
    """
    from connectors.pipeline import run_connector_sync

    # Re-seed client DB so customers table starts with exact 5 rows
    setup_client_database()

    tenant_id = 1
    connector_id = 888
    # Clean up previous connector records if any
    db_session.execute(text("DELETE FROM connectors WHERE id = 888;"))
    db_session.execute(text("DELETE FROM sources WHERE origin LIKE '%client_test_db%';"))
    db_session.commit()

    # Set up master keyring
    k1 = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    ring = MasterKeyRing(f"mk_v1:{k1}")
    set_master_keyring(ring)

    # Store connector in DB with encrypted password
    ciphertext, nonce, key_id, fingerprint, _ = encrypt_secret(
        db_session, tenant_id, connector_id, "db_password", "ReadOnlyPass123!"
    )

    conn_row = Connector(
        id=connector_id,
        tenant_id=tenant_id,
        type="postgres",
        name="Client CRM",
        config={
            "host": "localhost",
            "port": _client_db_port(),
            "database": "client_test_db",
            "user": "client_readonly",
            "sslmode": "disable",
            "selected_tables": ["public.customers"],
        },
        secret_ciphertext=ciphertext,
        secret_nonce=nonce,
        key_id=key_id,
        secret_fingerprint=fingerprint,
        status="active",
        schedule="manual",
    )
    db_session.add(conn_row)
    db_session.commit()

    # ── FIRST SYNC ────────────────────────────────────────────────────────────
    sync1, stats1 = run_connector_sync(db_session, tenant_id, connector_id)
    assert sync1.status == "success"
    assert stats1.added == 5
    assert stats1.changed == 0
    assert stats1.removed == 0
    assert stats1.unchanged == 0

    # Verify version 1 records in DB
    source = db_session.query(Source).filter(
        Source.tenant_id == tenant_id,
        Source.name == "Client CRM: public.customers"
    ).first()
    assert source is not None

    v1_records = db_session.query(Record).filter(
        Record.source_id == source.id,
        Record.version_no == 1,
    ).all()
    assert len(v1_records) == 5
    assert all(r.status == "active" for r in v1_records)

    # ── APPLY UPSTREAM MODIFICATIONS ──────────────────────────────────────────
    # Adds Frank (id=6), updates Bob (id=2), deletes Eve (id=5)
    apply_stage2_modifications()

    # ── SECOND SYNC ───────────────────────────────────────────────────────────
    sync2, stats2 = run_connector_sync(db_session, tenant_id, connector_id)
    assert sync2.status == "success"
    assert stats2.added == 1
    assert stats2.changed == 1
    assert stats2.removed == 1
    assert stats2.unchanged == 3

    # Verify version 2 records in DB
    v2_records = db_session.query(Record).filter(
        Record.source_id == source.id,
        Record.version_no == 2,
    ).all()
    # 5 active + 1 excluded (Eve) = 6 total rows
    assert len(v2_records) == 6

    # Verify Eve is marked as status='excluded' in version 2
    eve_v2 = next(r for r in v2_records if (r.metadata_ or {}).get("record_key") == "5")
    assert eve_v2.status == "excluded"
    assert eve_v2.metadata_["reason"] == "deleted_upstream"

    # Verify Frank is active in version 2
    frank_v2 = next(r for r in v2_records if (r.metadata_ or {}).get("record_key") == "6")
    assert frank_v2.status == "active"
    assert frank_v2.data["name"] == "Frank White"

    # Verify Bob is active with changed name in version 2
    bob_v2 = next(r for r in v2_records if (r.metadata_ or {}).get("record_key") == "2")
    assert bob_v2.status == "active"
    assert bob_v2.data["name"] == "Bob Updated"

    # ── VERIFY IMMUTABILITY OF VERSION 1 ──────────────────────────────────────
    v1_records_after = db_session.query(Record).filter(
        Record.source_id == source.id,
        Record.version_no == 1,
    ).all()
    assert len(v1_records_after) == 5
    bob_v1 = next(r for r in v1_records_after if (r.metadata_ or {}).get("record_key") == "2")
    assert bob_v1.data["name"] == "Bob Jones"  # Unchanged in Version 1!
