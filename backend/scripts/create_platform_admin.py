"""
backend/scripts/create_platform_admin.py — Bootstrap initial platform administrator.

Interactive via getpass or non-interactive via environment variables:
  LOCUS_ADMIN_EMAIL
  LOCUS_ADMIN_PASSWORD
  LOCUS_ADMIN_NAME

Enforces password strength, sets is_platform_admin=True and email_verified_at=now().
No hardcoded credentials.
"""

from datetime import datetime
import getpass
import os
import sys
from pathlib import Path

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

import config
from db import SessionLocal, User, Tenant, Membership
from auth.password import hash_password, validate_password_strength


def create_platform_admin():
    print("=" * 60)
    print("Ragify — Initial Platform Administrator Bootstrap")
    print("=" * 60)

    email = os.getenv("LOCUS_ADMIN_EMAIL")
    password = os.getenv("LOCUS_ADMIN_PASSWORD")
    display_name = os.getenv("LOCUS_ADMIN_NAME")

    if not email:
        email = input("Admin Email: ").strip()
    if not display_name:
        display_name = input("Admin Display Name: ").strip() or "Platform Admin"
    if not password:
        password = getpass.getpass("Admin Password: ").strip()
        confirm = getpass.getpass("Confirm Password: ").strip()
        if password != confirm:
            print("[ERROR] Passwords do not match.")
            sys.exit(1)

    clean_email = email.strip().lower()
    if not clean_email or "@" not in clean_email:
        print("[ERROR] Invalid email address.")
        sys.exit(1)

    pwd_err = validate_password_strength(password, email=clean_email)
    if pwd_err:
        print(f"[ERROR] Password does not meet security requirements: {pwd_err}")
        sys.exit(1)

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email.ilike(clean_email)).first()
        now = datetime.utcnow()
        if user:
            print(f"[INFO] Existing user found ({user.email}). Promoting to platform administrator...")
            user.is_platform_admin = True
            user.password_hash = hash_password(password)
            user.email_verified_at = now
            user.status = "active"
            db.commit()
            print(f"[OK] User {user.email} promoted to Platform Admin.")
        else:
            user = User(
                email=clean_email,
                display_name=display_name,
                password_hash=hash_password(password),
                email_verified_at=now,
                is_platform_admin=True,
                status="active",
            )
            db.add(user)
            db.flush()

            # Create an admin tenant
            tenant = Tenant(
                name="Platform Admin Workspace",
                slug=f"platform-admin-{user.id}",
                plan="enterprise",
                status="active",
            )
            db.add(tenant)
            db.flush()

            membership = Membership(
                user_id=user.id,
                tenant_id=tenant.id,
                role="owner",
            )
            db.add(membership)
            db.commit()
            print(f"[OK] Platform Admin user {user.email} created (ID: {user.id}, Workspace: {tenant.slug}).")
    except Exception as e:
        db.rollback()
        print(f"[ERROR] Failed to create platform admin: {e}")
        sys.exit(1)
    finally:
        db.close()


if __name__ == "__main__":
    create_platform_admin()
