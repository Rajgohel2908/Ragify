"""
backend/scripts/stage_ab_acceptance_evidence.py — Generates exact verbatim evidence for Stage A+B Acceptance Gate:
1. Superuser / Writer privilege refusal error output
2. Two-sync diff output showing {added, changed, removed, unchanged}
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

os.environ["ALLOW_PRIVATE_DB_HOSTS"] = "1"
os.environ["ALLOW_INSECURE_DB"] = "1"

from sqlalchemy import text
from db import SessionLocal, Connector
from vault.keys import MasterKeyRing, set_master_keyring, encrypt_secret
from connectors.postgres.connector import PostgresConnector
from connectors.pipeline import run_connector_sync
from scripts.make_client_db import setup_client_database, apply_stage2_modifications


def run_evidence():
    print("=" * 70)
    print("STAGE A+B GATE EVIDENCE: POSTGRESQL CONNECTOR PRIVILEGE REFUSAL")
    print("=" * 70)

    connector = PostgresConnector()

    # 1. Superuser Refusal
    cfg_super = {
        "host": "localhost",
        "port": 8887,
        "database": "client_test_db",
        "user": "client_superuser",
        "sslmode": "disable",
    }
    res_super = connector.test_connection(cfg_super, {"password": "SuperSecret123!"})
    print("\n[EVIDENCE 1: SUPERUSER REFUSAL]")
    print(f"Success: {res_super.success}")
    print(f"Refusal Reason: {res_super.refusal_reason}")
    print(f"Error Message: {res_super.message}")
    print("Remediation Snippet provided:\n" + res_super.remediation_snippet)

    # 2. Writer Refusal
    cfg_writer = {
        "host": "localhost",
        "port": 8887,
        "database": "client_test_db",
        "user": "client_writer",
        "sslmode": "disable",
    }
    res_writer = connector.test_connection(cfg_writer, {"password": "WriterPass123!"})
    print("\n[EVIDENCE 2: WRITER ROLE REFUSAL]")
    print(f"Success: {res_writer.success}")
    print(f"Refusal Reason: {res_writer.refusal_reason}")
    print(f"Error Message: {res_writer.message}")

    # 3. Readonly Acceptance
    cfg_readonly = {
        "host": "localhost",
        "port": 8887,
        "database": "client_test_db",
        "user": "client_readonly",
        "sslmode": "disable",
    }
    res_readonly = connector.test_connection(cfg_readonly, {"password": "ReadOnlyPass123!"})
    print("\n[EVIDENCE 3: READONLY ROLE ACCEPTANCE]")
    print(f"Success: {res_readonly.success}")
    print(f"Message: {res_readonly.message}")
    print(f"Server Version: {res_readonly.server_version}")

    print("\n" + "=" * 70)
    print("STAGE A+B GATE EVIDENCE: TWO-SYNC DIFF EXECUTION")
    print("=" * 70)

    setup_client_database()

    db = SessionLocal()
    db.execute(text("SELECT set_config('locus.tenant_id', '1', false)"))
    db.execute(text("DELETE FROM connectors WHERE id = 777;"))
    db.execute(text("DELETE FROM sources WHERE origin LIKE '%client_test_db%';"))
    db.commit()

    ring = MasterKeyRing("mk_v1:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef")
    set_master_keyring(ring)

    ciphertext, nonce, key_id, fingerprint, _ = encrypt_secret(
        db, 1, 777, "db_password", "ReadOnlyPass123!"
    )

    conn_row = Connector(
        id=777,
        tenant_id=1,
        type="postgres",
        name="Client CRM",
        config={
            "host": "localhost",
            "port": 8887,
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
    db.add(conn_row)
    db.commit()

    print("\n--- SYNC 1: Initial Ingest of 5 Customers ---")
    sync1, stats1 = run_connector_sync(db, 1, 777)
    print(f"Sync 1 Status: {sync1.status}")
    print(f"Sync 1 Stats: {stats1.to_dict()}")

    print("\n--- Modifying Upstream Database: +1 added, ~1 changed, -1 deleted ---")
    apply_stage2_modifications()

    print("\n--- SYNC 2: Resync Against Modified Upstream ---")
    sync2, stats2 = run_connector_sync(db, 1, 777)
    print(f"Sync 2 Status: {sync2.status}")
    print(f"Sync 2 Stats: {stats2.to_dict()}")

    db.close()
    print("\n" + "=" * 70)
    print("STAGE A+B EVIDENCE GENERATION COMPLETED SUCCESSFULLY")
    print("=" * 70)


if __name__ == "__main__":
    run_evidence()
