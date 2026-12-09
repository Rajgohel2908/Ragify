"""
backend/scripts/rotate_master_key.py — Master key rotation CLI script for Ragify Vault.
Re-encrypts all tenant data keys in tenant_keys using a new master key ID from LOCUS_MASTER_KEYS.
"""

import argparse
import os
import sys
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

_backend_dir = Path(__file__).resolve().parent.parent
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))
from env_loading import load_app_dotenv  # noqa: E402

# backend/.env, else the nearest parent .env; never under pytest (env_loading.py)
load_app_dotenv()

from db import SessionLocal
from vault.keys import get_master_keyring, rotate_tenant_keys


def main():
    parser = argparse.ArgumentParser(description="Rotate Ragify tenant data keys to a new master key ID.")
    parser.add_argument("--new-key-id", required=True, help="New master key ID present in LOCUS_MASTER_KEYS.")
    args = parser.parse_args()

    ring = get_master_keyring()
    available_keys = ring.list_key_ids()

    if args.new_key_id not in available_keys:
        print(f"[ERROR] Key ID '{args.new_key_id}' not found in LOCUS_MASTER_KEYS ring. Available: {available_keys}")
        sys.exit(1)

    print(f"[VAULT] Starting rotation to master key: '{args.new_key_id}'...")
    db = SessionLocal()
    try:
        count = rotate_tenant_keys(db, args.new_key_id)
        print(f"[VAULT SUCCESS] Rotated {count} tenant keys to master key '{args.new_key_id}'.")
    except Exception as e:
        print(f"[VAULT ERROR] Rotation failed: {e}")
        db.rollback()
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    main()
