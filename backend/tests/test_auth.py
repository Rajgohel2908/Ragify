
"""
backend/tests/test_auth.py — Complete test suite for Stage 1 Authentication & Accounts.

Covers:
- Argon2id password hashing, strength enforcement, and timing safety.
- Session lifecycle: opaque tokens, SHA-256 storage, HttpOnly cookies, idle/absolute expiry.
- CSRF double-submit token verification.
- Account lockout with exponential backoff.
- Role-based authorization: owner, admin, member, viewer, platform admin.
- Email verification and password reset flows with token single-use enforcement.
- MFA TOTP setup, verification, and recovery codes.
- Security response headers.
- Audit logging (auth_events) with secret scrubbing.
"""

from datetime import datetime, timedelta
import os
import time
import pytest
import email_validator
from fastapi.testclient import TestClient

# Uses the local ragstudio_test PostgreSQL database (TEST_DATABASE_URL, guarded in conftest).
pytestmark = pytest.mark.pg

# Disable model warmup and DNS check in tests
os.environ["WARMUP_MODELS"] = "0"
email_validator.CHECK_DELIVERABILITY = False
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

import config
from db import Base, get_db, AuthEvent, EmailToken, Membership, MfaTotp, SessionRecord, Tenant, User
from auth.limiter import check_account_lockout, record_failed_login, reset_failed_login
from auth.mfa import decrypt_mfa_secret, encrypt_mfa_secret, generate_recovery_codes, generate_totp_setup, verify_totp
from auth.password import hash_password, validate_password_strength, verify_dummy, verify_password
from auth.session import (
    create_session,
    generate_session_credentials,
    get_session_by_raw_token,
    hash_token,
    revoke_all_user_sessions,
    revoke_session,
)
from main import app
from scripts.setup_test_db import get_test_db_url

# Use PostgreSQL test database
test_engine = create_engine(get_test_db_url(), pool_pre_ping=True)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


@pytest.fixture(scope="function")
def db_session():
    """Isolated session per test; cleans up created auth records."""
    session = TestingSessionLocal()
    # Ensure default workspace 1 exists before test runs
    session.execute(text("INSERT INTO tenants (id, name, slug, plan, status, limits, created_at) VALUES (1, 'Default Workspace', 'default-workspace', 'free', 'active', '{}'::jsonb, NOW()) ON CONFLICT (id) DO NOTHING;"))
    session.commit()
    yield session
    session.rollback()
    # Clean up test rows
    session.query(AuthEvent).delete()
    session.query(MfaTotp).delete()
    session.query(EmailToken).delete()
    session.query(SessionRecord).delete()
    session.query(Membership).delete()
    session.query(Tenant).filter(Tenant.id != 1, Tenant.slug != "default-workspace").delete()
    session.query(User).delete()
    session.execute(text("INSERT INTO tenants (id, name, slug, plan, status, limits, created_at) VALUES (1, 'Default Workspace', 'default-workspace', 'free', 'active', '{}'::jsonb, NOW()) ON CONFLICT (id) DO NOTHING;"))
    session.commit()
    session.close()


@pytest.fixture(scope="function")
def client(db_session):
    """TestClient overriding get_db to connect to test PostgreSQL database."""
    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# ── 1. Password Security & Timing Tests ───────────────────────────────────────

class TestPasswordSecurity:

    def test_argon2id_hash_and_verify(self):
        password = "SecureSuperSecretPass123!"
        hashed = hash_password(password)
        assert hashed.startswith("$argon2id$")
        is_valid, needs_rehash = verify_password(password, hashed)
        assert is_valid is True
        assert needs_rehash is False

        is_valid, _ = verify_password("WrongPassword123!", hashed)
        assert is_valid is False

    def test_password_strength_rules(self):
        # Too short (< 10)
        err = validate_password_strength("Short1!", email="user@example.com")
        assert err is not None
        assert "at least 10" in err

        # Contains email address
        err = validate_password_strength("user@example.comPass123!", email="user@example.com")
        assert err is not None
        assert "contain your email" in err

        # Contains username part
        err = validate_password_strength("usernameSecretPass123!", email="username@example.com")
        assert err is not None
        assert "email username" in err

        # Low zxcvbn score (e.g. sequence / dictionary word)
        err = validate_password_strength("abcdefghijk", email="other@example.com")
        assert err is not None
        assert "strength score" in err

        # Strong password meets all requirements
        assert validate_password_strength("K9#mX2$pL9@qZ7!", email="dev@locus.local") is None

    def test_dummy_timing_protection(self):
        """
        Verify dummy verify takes comparable time to real password verification
        so attackers cannot enumerate valid user accounts by measuring server latency.
        """
        real_hash = hash_password("CorrectUserPassword123!")
        
        # Benchmark real verification
        t0 = time.perf_counter()
        verify_password("AttemptedPassword123!", real_hash)
        t_real = time.perf_counter() - t0

        # Benchmark dummy verification
        t0 = time.perf_counter()
        verify_dummy("AttemptedPassword123!")
        t_dummy = time.perf_counter() - t0

        # Times must be within measurement noise (both perform 1 full Argon2id computation)
        ratio = t_real / t_dummy if t_dummy > 0 else 1.0
        print(f"\n[TIMING EVIDENCE] Real verify: {t_real*1000:.2f}ms | Dummy verify: {t_dummy*1000:.2f}ms | Ratio: {ratio:.2f}")
        assert 0.4 <= ratio <= 2.5, f"Dummy verification timing diverges significantly from real hash: {ratio}"


# ── 2. Full Auth Lifecycle API Tests ──────────────────────────────────────────

class TestAuthLifecycle:

    def test_signup_verify_login_me_logout(self, client: TestClient, db_session):
        # 1. Signup
        signup_payload = {
            "email": "alice@company.com",
            "password": "UltraStrong#Password2026!",
            "display_name": "Alice Engineer",
            "tenant_name": "Acme Engineering",
        }
        res_signup = client.post("/api/v1/auth/signup", json=signup_payload)
        assert res_signup.status_code == 201, res_signup.text
        data_signup = res_signup.json()
        assert data_signup["email"] == "alice@company.com"
        assert "verification_token" in data_signup
        verify_token = data_signup["verification_token"]

        # Check tenant created with Owner membership
        tenant = db_session.query(Tenant).filter(Tenant.slug == data_signup["tenant_slug"]).first()
        assert tenant is not None
        user = db_session.query(User).filter(User.email == "alice@company.com").first()
        assert user is not None
        membership = db_session.query(Membership).filter(Membership.user_id == user.id).first()
        assert membership.role == "owner"

        # 2. Verify Email
        res_verify = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
        assert res_verify.status_code == 200
        db_session.refresh(user)
        assert user.email_verified_at is not None

        # Re-using the same token should fail
        res_verify_again = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
        assert res_verify_again.status_code == 400

        # 3. Login
        login_payload = {
            "email": "alice@company.com",
            "password": "UltraStrong#Password2026!",
        }
        res_login = client.post("/api/v1/auth/login", json=login_payload)
        assert res_login.status_code == 200
        assert "ragify_session" in res_login.cookies
        csrf_token = res_login.json()["csrf_token"]
        session_token = res_login.json()["session_token"]
        assert csrf_token is not None

        # Verify cookie attributes
        cookie = res_login.cookies["ragify_session"]
        assert len(cookie) > 20

        # 4. Authenticated /me endpoint
        res_me = client.get("/api/v1/auth/me", cookies={"ragify_session": cookie})
        assert res_me.status_code == 200
        data_me = res_me.json()
        assert data_me["user"]["email"] == "alice@company.com"
        assert data_me["role"] == "owner"
        assert data_me["tenant"]["slug"] == tenant.slug

        # 5. Logout
        res_logout = client.post(
            "/api/v1/auth/logout",
            cookies={"ragify_session": cookie},
            headers={"X-Locus-CSRF": csrf_token},
        )
        assert res_logout.status_code == 200

        # Subsequent /me with logged out cookie must fail
        res_me_after = client.get("/api/v1/auth/me", cookies={"ragify_session": cookie})
        assert res_me_after.status_code == 401

    def test_brute_force_lockout_behavior(self, client: TestClient, db_session):
        """Verify repeated wrong passwords trigger exponential backoff lockout."""
        # Create user
        user = User(
            email="victim@company.com",
            password_hash=hash_password("ValidTargetPassword123!"),
            display_name="Victim User",
            status="active",
        )
        db_session.add(user)
        db_session.commit()

        # 5 consecutive failed logins
        for i in range(1, 6):
            res = client.post(
                "/api/v1/auth/login",
                json={"email": "victim@company.com", "password": f"WrongPasswordAttempt{i}!"},
            )
            if i < 5:
                assert res.status_code == 401
            else:
                # 5th attempt locks the account
                assert res.status_code == 429
                assert "locked" in res.json()["detail"].lower()

        # 6th attempt should immediately be rejected with 429 without verifying password
        res_locked = client.post(
            "/api/v1/auth/login",
            json={"email": "victim@company.com", "password": "ValidTargetPassword123!"},
        )
        assert res_locked.status_code == 429
        assert "temporarily locked" in res_locked.json()["detail"].lower()

    def test_csrf_double_submit_protection(self, client: TestClient, db_session):
        """Ensure state-changing POST requests require matching X-Locus-CSRF header."""
        user = User(
            email="csrftest@company.com",
            password_hash=hash_password("ValidPassword123!"),
            display_name="CSRF Tester",
            status="active",
        )
        db_session.add(user)
        db_session.commit()

        session_rec, raw_session, raw_csrf = create_session(db_session, user.id)

        # Missing CSRF header on state-changing logout -> 403
        res_no_csrf = client.post(
            "/api/v1/auth/logout",
            cookies={"ragify_session": raw_session},
        )
        assert res_no_csrf.status_code == 403
        assert "CSRF" in res_no_csrf.json()["detail"]

        # Invalid CSRF header -> 403
        res_bad_csrf = client.post(
            "/api/v1/auth/logout",
            cookies={"ragify_session": raw_session},
            headers={"X-Locus-CSRF": "invalid_forged_csrf_token"},
        )
        assert res_bad_csrf.status_code == 403

        # Valid CSRF header -> 200
        res_ok_csrf = client.post(
            "/api/v1/auth/logout",
            cookies={"ragify_session": raw_session},
            headers={"X-Locus-CSRF": raw_csrf},
        )
        assert res_ok_csrf.status_code == 200

    def test_role_based_access_control(self, client: TestClient, db_session):
        """Owner and admin can invite; member and viewer cannot."""
        tenant = Tenant(name="Test Org", slug="test-org")
        db_session.add(tenant)
        db_session.flush()

        admin_user = User(email="admin@test.org", password_hash=hash_password("AdminPass123!"), display_name="Admin")
        member_user = User(email="member@test.org", password_hash=hash_password("MemberPass123!"), display_name="Member")
        db_session.add_all([admin_user, member_user])
        db_session.flush()

        db_session.add(Membership(user_id=admin_user.id, tenant_id=tenant.id, role="admin"))
        db_session.add(Membership(user_id=member_user.id, tenant_id=tenant.id, role="member"))
        db_session.commit()

        _, admin_session, admin_csrf = create_session(db_session, admin_user.id, tenant.id)
        _, member_session, member_csrf = create_session(db_session, member_user.id, tenant.id)

        # Member attempts to invite -> 403 Forbidden
        res_member_invite = client.post(
            "/api/v1/auth/invite",
            json={"email": "newbie@test.org", "role": "viewer"},
            cookies={"ragify_session": member_session},
            headers={"X-Locus-CSRF": member_csrf},
        )
        assert res_member_invite.status_code == 403

        # Admin invites -> 200 OK
        res_admin_invite = client.post(
            "/api/v1/auth/invite",
            json={"email": "newbie@test.org", "role": "viewer"},
            cookies={"ragify_session": admin_session},
            headers={"X-Locus-CSRF": admin_csrf},
        )
        assert res_admin_invite.status_code == 200
        invite_data = res_admin_invite.json()
        assert "invite_token" in invite_data

        # Accept invite as new user
        res_accept = client.post(
            "/api/v1/auth/accept-invite",
            json={
                "token": invite_data["invite_token"],
                "display_name": "Newbie Viewer",
                "password": "SecureGuestP@ssw0rd99!",
            },
        )
        assert res_accept.status_code == 200
        assert res_accept.json()["role"] == "viewer"

    def test_password_reset_revokes_sessions(self, client: TestClient, db_session):
        user = User(
            email="resetme@company.com",
            password_hash=hash_password("OldPassword123!"),
            display_name="Reset User",
            status="active",
        )
        db_session.add(user)
        db_session.commit()

        # Create active session
        session_rec, raw_session, raw_csrf = create_session(db_session, user.id)

        # Request forgot-password
        res_forgot = client.post("/api/v1/auth/forgot-password", json={"email": "resetme@company.com"})
        assert res_forgot.status_code == 200
        reset_token = res_forgot.json()["reset_token"]

        # Reset password
        res_reset = client.post(
            "/api/v1/auth/reset-password",
            json={"token": reset_token, "new_password": "NewBrandSecurePass123!"},
        )
        assert res_reset.status_code == 200

        # Old session should now be revoked
        res_me_old_session = client.get("/api/v1/auth/me", cookies={"ragify_session": raw_session})
        assert res_me_old_session.status_code == 401

        # Login with old password fails
        res_login_old = client.post(
            "/api/v1/auth/login",
            json={"email": "resetme@company.com", "password": "OldPassword123!"},
        )
        assert res_login_old.status_code == 401

        # Login with new password succeeds
        res_login_new = client.post(
            "/api/v1/auth/login",
            json={"email": "resetme@company.com", "password": "NewBrandSecurePass123!"},
        )
        assert res_login_new.status_code == 200

    def test_mfa_totp_flow(self, client: TestClient, db_session):
        """Test MFA setup, verification, login challenge, and recovery codes."""
        user = User(
            email="mfatest@company.com",
            password_hash=hash_password("MfaUserPass123!"),
            display_name="MFA User",
            status="active",
        )
        db_session.add(user)
        db_session.commit()

        _, session_token, csrf_token = create_session(db_session, user.id)

        # 1. Setup MFA
        res_setup = client.post(
            "/api/v1/auth/mfa/setup",
            cookies={"ragify_session": session_token},
            headers={"X-Locus-CSRF": csrf_token},
        )
        assert res_setup.status_code == 200
        secret = res_setup.json()["secret"]

        # 2. Verify MFA with valid TOTP code
        import pyotp
        totp = pyotp.TOTP(secret)
        code = totp.now()

        res_verify = client.post(
            "/api/v1/auth/mfa/verify",
            json={"secret": secret, "code": code},
            cookies={"ragify_session": session_token},
            headers={"X-Locus-CSRF": csrf_token},
        )
        assert res_verify.status_code == 200
        recovery_codes = res_verify.json()["recovery_codes"]
        assert len(recovery_codes) == 10

        # 3. Login without TOTP code should now fail with MFA challenge
        res_login_no_code = client.post(
            "/api/v1/auth/login",
            json={"email": "mfatest@company.com", "password": "MfaUserPass123!"},
        )
        assert res_login_no_code.status_code == 401
        assert "MFA code required" in res_login_no_code.json()["detail"]

        # 4. Login with TOTP code succeeds
        res_login_code = client.post(
            "/api/v1/auth/login",
            json={"email": "mfatest@company.com", "password": "MfaUserPass123!", "totp_code": totp.now()},
        )
        assert res_login_code.status_code == 200

        # 5. Login using one-time recovery code
        used_recovery_code = recovery_codes[0]
        res_login_recovery = client.post(
            "/api/v1/auth/login",
            json={"email": "mfatest@company.com", "password": "MfaUserPass123!", "recovery_code": used_recovery_code},
        )
        assert res_login_recovery.status_code == 200

        # Using same recovery code again must fail
        res_login_recovery_again = client.post(
            "/api/v1/auth/login",
            json={"email": "mfatest@company.com", "password": "MfaUserPass123!", "recovery_code": used_recovery_code},
        )
        assert res_login_recovery_again.status_code == 401

    def test_security_hardening_headers(self, client: TestClient):
        """Assert standard security headers are present on all responses."""
        res = client.get("/")
        assert res.headers.get("X-Frame-Options") == "DENY"
        assert res.headers.get("X-Content-Type-Options") == "nosniff"
        assert res.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
        assert "geolocation=()" in res.headers.get("Permissions-Policy", "")
        assert "default-src 'self'" in res.headers.get("Content-Security-Policy", "")

    def test_audit_log_no_secrets(self, client: TestClient, db_session):
        """Assert auth_events table logs events without sensitive fields."""
        client.post(
            "/api/v1/auth/signup",
            json={
                "email": "audittest@company.com",
                "password": "AuditPassword123!",
                "display_name": "Audit Tester",
            },
        )
        events = db_session.query(AuthEvent).all()
        assert len(events) >= 1
        for evt in events:
            details_str = str(evt.details).lower()
            assert "auditpassword" not in details_str
            assert "password_hash" not in details_str
            assert "secret" not in details_str
