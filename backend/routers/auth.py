"""
backend/routers/auth.py — Authentication and user account lifecycle router.

Endpoints under /api/v1/auth:
- signup, verify-email, login, logout, me
- forgot-password, reset-password
- invite, accept-invite
- mfa/setup, mfa/verify, mfa/disable
"""

from datetime import datetime, timedelta
import re
import secrets
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Request, Response, status
from fastapi.routing import APIRoute
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.orm import Session
import email_validator

# Disable slow/blocking DNS MX lookups during email validation
email_validator.CHECK_DELIVERABILITY = False

import config
from db import get_db, set_tenant_context, AuthEvent, EmailToken, Membership, MfaTotp, SessionRecord, Tenant, User, Space
from auth.audit import log_auth_event
from auth.dependencies import AuthContext, get_current_auth, require_role
from auth.limiter import check_account_lockout, enforce_auth_ip_rate_limit, extract_client_ip, is_ip_rate_limited, record_failed_login, record_ip_attempt, reset_failed_login
from auth.mailer import get_mailer
from auth.mfa import decrypt_mfa_secret, encrypt_mfa_secret, generate_recovery_codes, generate_totp_setup, verify_totp
from auth.password import hash_password, validate_password_strength, verify_dummy, verify_password
from auth.session import clear_auth_cookies, create_session, hash_token, revoke_all_user_sessions, revoke_session, set_auth_cookies
from generation.llm import apply_llm_config_update, serialize_llm_config, test_llm_connection

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class SignupRequest(BaseModel):
    email: EmailStr
    password: str
    display_name: str = Field(min_length=1, max_length=100)
    tenant_name: Optional[str] = Field(default=None, max_length=100)


class VerifyEmailRequest(BaseModel):
    token: str


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    totp_code: Optional[str] = None
    recovery_code: Optional[str] = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str


class InviteRequest(BaseModel):
    email: EmailStr
    role: str = Field(pattern="^(admin|member|viewer)$")


class AcceptInviteRequest(BaseModel):
    token: str
    display_name: Optional[str] = None
    password: Optional[str] = None


class MfaVerifyRequest(BaseModel):
    secret: str
    code: str


class MfaDisableRequest(BaseModel):
    password: str
    code: Optional[str] = None


def _slugify(text: str) -> str:
    slug = re.sub(r"[^\w\s-]", "", text).strip().lower()
    slug = re.sub(r"[-\s]+", "-", slug)
    return slug or "workspace"


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(
    req: SignupRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Register a new user account, create their default workspace (Tenant),
    assign Owner role, and issue an email verification token.
    """
    client_ip = extract_client_ip(request)
    user_agent = request.headers.get("user-agent")
    enforce_auth_ip_rate_limit(db, request, "auth_signup", limit_rpm=10)

    email_clean = req.email.strip().lower()

    # Password policy check
    pwd_err = validate_password_strength(req.password, email=email_clean)
    if pwd_err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=pwd_err)

    # Check if user already exists
    existing = db.query(User).filter(User.email.ilike(email_clean)).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An account with this email address already exists.",
        )

    # Create User with auto-verified status
    pwd_hash = hash_password(req.password)
    now = datetime.utcnow()
    user = User(
        email=email_clean,
        email_verified_at=now,
        password_hash=pwd_hash,
        display_name=req.display_name.strip(),
        status="active",
        is_platform_admin=False,
        failed_login_count=0,
    )
    db.add(user)
    db.flush()

    # Create initial Tenant
    tenant_title = req.tenant_name.strip() if req.tenant_name else f"{user.display_name}'s Workspace"
    base_slug = _slugify(tenant_title)
    slug = base_slug
    counter = 1
    while db.query(Tenant).filter(Tenant.slug == slug).first():
        slug = f"{base_slug}-{counter}"
        counter += 1

    tenant = Tenant(
        name=tenant_title,
        slug=slug,
        plan="free",
        status="active",
        limits={
            "max_documents": config.MAX_DOCUMENTS_DEFAULT,
            "max_assistants": 5,
            "max_spaces": 10,
            "max_users": 10,
        },
    )
    db.add(tenant)
    db.flush()

    # Bind RLS tenant context before inserting tenant-scoped rows (e.g. Space)
    set_tenant_context(db, tenant.id)

    # Create default Space for initial Tenant
    space = Space(
        tenant_id=tenant.id,
        name="Default Space",
        slug="default",
        description="Default space for all sources",
    )
    db.add(space)
    db.flush()

    # Assign Owner role
    membership = Membership(
        user_id=user.id,
        tenant_id=tenant.id,
        role="owner",
    )
    db.add(membership)

    # Generate verification token record (kept for API/test compatibility)
    raw_verify_token = secrets.token_urlsafe(32)
    verify_token_hash = hash_token(raw_verify_token)
    email_token = EmailToken(
        user_id=user.id,
        tenant_id=tenant.id,
        purpose="verify_email",
        email=user.email,
        token_hash=verify_token_hash,
        expires_at=now + timedelta(days=2),
    )
    db.add(email_token)

    # Automatically create session and authenticate user
    session_rec, raw_session, raw_csrf = create_session(
        db=db,
        user_id=user.id,
        tenant_id=tenant.id,
        ip=client_ip,
        user_agent=user_agent,
    )

    is_https = request.url.scheme == "https"
    set_auth_cookies(response, raw_session, raw_csrf, is_secure=is_https)

    # Audit event
    log_auth_event(
        db=db,
        event="signup",
        user_id=user.id,
        tenant_id=tenant.id,
        ip=client_ip,
        user_agent=user_agent,
        details={"email": user.email, "tenant_slug": tenant.slug},
    )
    db.commit()

    resp_data = {
        "status": "success",
        "message": "Account created successfully.",
        "user_id": user.id,
        "email": user.email,
        "tenant_id": tenant.id,
        "tenant_slug": tenant.slug,
    }
    if not config.IS_PRODUCTION:
        resp_data["verification_token"] = raw_verify_token
        resp_data["session_token"] = raw_session
        resp_data["csrf_token"] = raw_csrf
    return resp_data


@router.post("/verify-email")
def verify_email(
    req: VerifyEmailRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Verify email address with verification token."""
    client_ip = extract_client_ip(request)
    user_agent = request.headers.get("user-agent")
    enforce_auth_ip_rate_limit(db, request, "auth_verify", limit_rpm=20)

    token_hash = hash_token(req.token.strip())
    email_token = (
        db.query(EmailToken)
        .filter(
            EmailToken.token_hash == token_hash,
            EmailToken.purpose == "verify_email",
        )
        .first()
    )

    if not email_token or email_token.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification token.",
        )

    if datetime.utcnow() > email_token.expires_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Verification token has expired.",
        )

    user = db.query(User).filter(User.id == email_token.user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    email_token.used_at = datetime.utcnow()
    user.email_verified_at = datetime.utcnow()

    log_auth_event(
        db=db,
        event="email_verified",
        user_id=user.id,
        tenant_id=email_token.tenant_id,
        ip=client_ip,
        user_agent=user_agent,
    )
    db.commit()

    return {"status": "success", "message": "Email address verified successfully."}


@router.post("/login")
def login(
    req: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Authenticate user, verify password with Argon2id and constant-work dummy pad,
    check lockout, handle MFA if enabled, rotate session, and issue HttpOnly cookie.
    """
    client_ip = extract_client_ip(request)
    user_agent = request.headers.get("user-agent")

    # DB-backed proxy-aware IP rate limit check + in-memory guard
    enforce_auth_ip_rate_limit(db, request, "auth_login", limit_rpm=20)
    record_ip_attempt(client_ip)
    if is_ip_rate_limited(client_ip, max_requests_per_minute=20):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many login attempts from this IP address. Please wait a moment.",
        )

    email_clean = req.email.strip().lower()
    user = db.query(User).filter(User.email.ilike(email_clean)).first()

    # Constant-time dummy verification if user not found
    if not user:
        verify_dummy(req.password)
        log_auth_event(
            db=db,
            event="login_failed",
            ip=client_ip,
            user_agent=user_agent,
            details={"email": email_clean, "reason": "user_not_found"},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    # Check account status
    if user.status != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account has been disabled.")

    # Check lockout
    is_locked, remaining_secs = check_account_lockout(user)
    if is_locked:
        log_auth_event(
            db=db,
            event="login_blocked_locked",
            user_id=user.id,
            ip=client_ip,
            user_agent=user_agent,
            details={"remaining_seconds": remaining_secs},
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Account is temporarily locked due to too many failed attempts. Try again in {remaining_secs} seconds.",
        )

    # Verify password
    is_valid, needs_rehash = verify_password(req.password, user.password_hash)
    if not is_valid:
        failed_count = record_failed_login(db, user)
        is_locked_now, locked_secs = check_account_lockout(user)
        log_auth_event(
            db=db,
            event="login_failed",
            user_id=user.id,
            ip=client_ip,
            user_agent=user_agent,
            details={"failed_count": failed_count, "locked": is_locked_now},
        )
        db.commit()

        if is_locked_now:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Account locked due to {failed_count} failed attempts. Try again in {locked_secs} seconds.",
            )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    # Check MFA TOTP if configured
    mfa_record = db.query(MfaTotp).filter(MfaTotp.user_id == user.id, MfaTotp.confirmed_at.isnot(None)).first()
    if mfa_record:
        totp_ok = False
        if req.totp_code:
            plain_secret = decrypt_mfa_secret(mfa_record.secret_ciphertext)
            totp_ok = verify_totp(plain_secret, req.totp_code)

        # Check recovery code fallback
        if not totp_ok and req.recovery_code:
            rec_code_hash = hash_token(req.recovery_code.strip().upper())
            hashes = list(mfa_record.recovery_code_hashes or [])
            if rec_code_hash in hashes:
                totp_ok = True
                hashes.remove(rec_code_hash)
                mfa_record.recovery_code_hashes = hashes
                db.commit()

        if not totp_ok:
            if req.totp_code or req.recovery_code:
                record_failed_login(db, user)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="MFA code required or invalid.",
                headers={"X-Locus-MFA-Required": "true"},
            )

    # Successful login: reset failed login counts
    reset_failed_login(db, user)

    # Rehash password if parameters changed
    if needs_rehash:
        user.password_hash = hash_password(req.password)
        db.commit()

    # Resolve active tenant
    membership = (
        db.query(Membership)
        .filter(Membership.user_id == user.id)
        .order_by(Membership.id.asc())
        .first()
    )
    tenant_id = membership.tenant_id if membership else None
    role = membership.role if membership else None

    # Rotate session: create new session and set cookies
    session_rec, raw_session, raw_csrf = create_session(
        db=db,
        user_id=user.id,
        tenant_id=tenant_id,
        ip=client_ip,
        user_agent=user_agent,
    )

    is_https = request.url.scheme == "https"
    set_auth_cookies(response, raw_session, raw_csrf, is_secure=is_https)

    log_auth_event(
        db=db,
        event="login",
        user_id=user.id,
        tenant_id=tenant_id,
        ip=client_ip,
        user_agent=user_agent,
    )
    db.commit()

    return {
        "status": "success",
        "user": {
            "id": user.id,
            "email": user.email,
            "display_name": user.display_name,
            "is_platform_admin": user.is_platform_admin,
            "email_verified": user.email_verified_at is not None,
        },
        "tenant_id": tenant_id,
        "role": role,
        "csrf_token": raw_csrf,
        "session_token": raw_session,  # returned for API/CLI consumers
    }


class LogoutRequest(BaseModel):
    all_sessions: bool = False


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    body: Optional[LogoutRequest] = None,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """Revoke current session (or all sessions if all_sessions=True) and clear cookies."""
    if body and body.all_sessions and auth.user:
        revoke_all_user_sessions(db, auth.user.id)
    else:
        revoke_session(db, auth.session)
    is_https = request.url.scheme == "https"
    clear_auth_cookies(response, is_secure=is_https)

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    log_auth_event(
        db=db,
        event="logout",
        user_id=auth.user.id,
        tenant_id=auth.tenant.id if auth.tenant else None,
        ip=client_ip,
        user_agent=user_agent,
    )
    db.commit()

    return {"status": "success", "message": "Logged out successfully."}


@router.get("/me")
def me(
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """Return currently authenticated user, active tenant, and permissions."""
    mfa_record = (
        db.query(MfaTotp)
        .filter(MfaTotp.user_id == auth.user.id, MfaTotp.confirmed_at.isnot(None))
        .first()
    )

    csrf_token = request.cookies.get(config.LOCUS_CSRF_COOKIE_NAME)

    return {
        "user": {
            "id": auth.user.id,
            "email": auth.user.email,
            "display_name": auth.user.display_name,
            "is_platform_admin": auth.user.is_platform_admin,
            "email_verified": auth.user.email_verified_at is not None,
            "mfa_enabled": mfa_record is not None,
            "created_at": auth.user.created_at.isoformat(),
            "chat_preferences": (
                auth.user.preferences.get("chat_preferences", {})
                if isinstance(getattr(auth.user, "preferences", None), dict)
                else {}
            ),
        },
        "tenant": {
            "id": auth.tenant.id,
            "name": auth.tenant.name,
            "slug": auth.tenant.slug,
            "plan": auth.tenant.plan,
            "status": auth.tenant.status,
            "limits": auth.tenant.limits,
        }
        if auth.tenant
        else None,
        "role": auth.role,
        "session": {
            "id": auth.session.id,
            "created_at": auth.session.created_at.isoformat(),
            "last_seen_at": auth.session.last_seen_at.isoformat(),
            "expires_at": auth.session.expires_at.isoformat(),
        },
        "csrf_token": csrf_token,
    }


@router.get("/csrf")
def get_csrf_token(
    response: Response,
    request: Request,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """
    Return or refresh the CSRF token for the active session.
    Sets the non-HttpOnly locus_csrf cookie and returns the token.
    """
    raw_csrf = secrets.token_urlsafe(32)
    auth.session.csrf_token_hash = hash_token(raw_csrf)
    db.commit()

    samesite = config.RAGIFY_COOKIE_SAMESITE
    if samesite not in ("lax", "strict", "none"):
        samesite = "lax"
    secure = (request.url.scheme == "https") or config.RAGIFY_COOKIE_SECURE or (samesite == "none")
    cookie_kwargs = {
        "httponly": False,
        "samesite": samesite,
        "secure": secure,
        "path": "/",
        "max_age": config.RAGIFY_SESSION_ABSOLUTE_LIFETIME_SECS,
    }
    if config.RAGIFY_COOKIE_DOMAIN:
        cookie_kwargs["domain"] = config.RAGIFY_COOKIE_DOMAIN

    response.set_cookie(
        key=config.RAGIFY_CSRF_COOKIE_NAME,
        value=raw_csrf,
        **cookie_kwargs,
    )
    return {"csrf_token": raw_csrf}


@router.post("/forgot-password")
def forgot_password(
    req: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Initiate password reset. Always returns a generic 200 to prevent user enumeration.
    """
    client_ip = extract_client_ip(request)
    user_agent = request.headers.get("user-agent")
    enforce_auth_ip_rate_limit(db, request, "auth_forgot", limit_rpm=10)

    email_clean = req.email.strip().lower()
    user = db.query(User).filter(User.email.ilike(email_clean)).first()

    raw_reset_token = None
    if user and user.status == "active":
        raw_reset_token = secrets.token_urlsafe(32)
        reset_hash = hash_token(raw_reset_token)

        email_token = EmailToken(
            user_id=user.id,
            purpose="reset_password",
            email=user.email,
            token_hash=reset_hash,
            expires_at=datetime.utcnow() + timedelta(hours=2),
        )
        db.add(email_token)

        log_auth_event(
            db=db,
            event="password_reset_requested",
            user_id=user.id,
            ip=client_ip,
            user_agent=user_agent,
        )
        db.commit()

        mailer = get_mailer()
        mailer.send_email(
            to_email=user.email,
            subject="Reset your Ragify password",
            text_body=(
                f"Hello {user.display_name},\n\n"
                f"A password reset was requested. Use this reset token:\n{raw_reset_token}\n\n"
                "This token will expire in 2 hours. If you did not request this, you can ignore this email."
            ),
        )

    resp = {
        "status": "success",
        "message": "If an account with that email exists, password reset instructions have been sent.",
    }
    # Return reset_token only in non-production dev/test mode
    if raw_reset_token and not config.IS_PRODUCTION:
        resp["reset_token"] = raw_reset_token
    return resp


@router.post("/reset-password")
def reset_password(
    req: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Validate reset token and update password. Revokes all existing sessions."""
    client_ip = extract_client_ip(request)
    user_agent = request.headers.get("user-agent")
    enforce_auth_ip_rate_limit(db, request, "auth_reset", limit_rpm=10)

    token_hash = hash_token(req.token.strip())
    email_token = (
        db.query(EmailToken)
        .filter(
            EmailToken.token_hash == token_hash,
            EmailToken.purpose == "reset_password",
        )
        .first()
    )

    if not email_token or email_token.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token.")

    if datetime.utcnow() > email_token.expires_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired.")

    user = db.query(User).filter(User.id == email_token.user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    pwd_err = validate_password_strength(req.new_password, email=user.email)
    if pwd_err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=pwd_err)

    user.password_hash = hash_password(req.new_password)
    user.failed_login_count = 0
    user.locked_until = None
    email_token.used_at = datetime.utcnow()

    # Revoke all existing sessions on password change
    revoke_all_user_sessions(db, user.id)

    log_auth_event(
        db=db,
        event="password_reset",
        user_id=user.id,
        ip=client_ip,
        user_agent=user_agent,
    )
    db.commit()

    return {"status": "success", "message": "Password updated successfully. Please log in with your new password."}


@router.post("/invite")
def invite_user(
    req: InviteRequest,
    request: Request,
    auth: AuthContext = Depends(require_role(["owner", "admin"])),
    db: Session = Depends(get_db),
):
    """Invite a new member to the current workspace (requires Owner or Admin)."""
    if not auth.tenant:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No active tenant context.")

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    target_email = req.email.strip().lower()

    # Check if target already a member of this tenant
    existing_user = db.query(User).filter(User.email.ilike(target_email)).first()
    if existing_user:
        existing_mem = (
            db.query(Membership)
            .filter(
                Membership.user_id == existing_user.id,
                Membership.tenant_id == auth.tenant.id,
            )
            .first()
        )
        if existing_mem:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="User is already a member of this workspace.",
            )

    raw_invite_token = secrets.token_urlsafe(32)
    invite_hash = hash_token(raw_invite_token)

    email_token = EmailToken(
        user_id=existing_user.id if existing_user else None,
        tenant_id=auth.tenant.id,
        purpose="invite",
        email=target_email,
        role=req.role,
        token_hash=invite_hash,
        expires_at=datetime.utcnow() + timedelta(days=7),
        created_by=auth.user.id,
    )
    db.add(email_token)

    log_auth_event(
        db=db,
        event="invite_sent",
        user_id=auth.user.id,
        tenant_id=auth.tenant.id,
        ip=client_ip,
        user_agent=user_agent,
        details={"invited_email": target_email, "role": req.role},
    )
    db.commit()

    mailer = get_mailer()
    mailer.send_email(
        to_email=target_email,
        subject=f"Invitation to join {auth.tenant.name} on Ragify",
        text_body=(
            f"You have been invited to join {auth.tenant.name} on Ragify as a {req.role}.\n\n"
            f"Accept your invitation with this token:\n{raw_invite_token}\n\n"
            "This invitation will expire in 7 days."
        ),
    )

    invite_resp = {
        "status": "success",
        "message": f"Invitation sent to {target_email}.",
        "tenant_id": auth.tenant.id,
        "role": req.role,
    }
    if not config.IS_PRODUCTION:
        invite_resp["invite_token"] = raw_invite_token
    return invite_resp


@router.post("/accept-invite")
def accept_invite(
    req: AcceptInviteRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Accept an invitation to join a workspace."""
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    token_hash = hash_token(req.token.strip())
    email_token = (
        db.query(EmailToken)
        .filter(
            EmailToken.token_hash == token_hash,
            EmailToken.purpose == "invite",
        )
        .first()
    )

    if not email_token or email_token.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired invite token.")

    if datetime.utcnow() > email_token.expires_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invitation has expired.")

    user = db.query(User).filter(User.email.ilike(email_token.email)).first()
    if not user:
        if not req.password or not req.display_name:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New users must provide display_name and password to accept invitation.",
            )
        pwd_err = validate_password_strength(req.password, email=email_token.email)
        if pwd_err:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=pwd_err)

        user = User(
            email=email_token.email,
            email_verified_at=datetime.utcnow(),
            password_hash=hash_password(req.password),
            display_name=req.display_name.strip(),
            status="active",
        )
        db.add(user)
        db.flush()

    # Create membership
    membership = Membership(
        user_id=user.id,
        tenant_id=email_token.tenant_id,
        role=email_token.role or "member",
    )
    db.add(membership)
    email_token.used_at = datetime.utcnow()

    log_auth_event(
        db=db,
        event="invite_accepted",
        user_id=user.id,
        tenant_id=email_token.tenant_id,
        ip=client_ip,
        user_agent=user_agent,
        details={"role": membership.role},
    )
    db.commit()

    return {
        "status": "success",
        "message": "Invitation accepted. You are now a member of the workspace.",
        "tenant_id": email_token.tenant_id,
        "role": membership.role,
    }


# ── MFA Routes ────────────────────────────────────────────────────────────────

@router.post("/mfa/setup")
def mfa_setup(
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """Generate TOTP secret and provisioning URI for setup, storing pending secret server-side."""
    secret, uri = generate_totp_setup(email=auth.user.email, issuer="Ragify")
    encrypted_secret = encrypt_mfa_secret(secret)
    mfa_rec = db.query(MfaTotp).filter(MfaTotp.user_id == auth.user.id).first()
    if not mfa_rec:
        mfa_rec = MfaTotp(
            user_id=auth.user.id,
            secret_ciphertext=encrypted_secret,
            confirmed_at=None,
            recovery_code_hashes=[],
        )
        db.add(mfa_rec)
    elif mfa_rec.confirmed_at is None:
        mfa_rec.secret_ciphertext = encrypted_secret
    db.commit()
    return {
        "secret": secret,
        "provisioning_uri": uri,
        "message": "Scan the QR code or enter secret into your authenticator app, then verify with a 6-digit code.",
    }


@router.post("/mfa/verify")
def mfa_verify(
    req: MfaVerifyRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """Verify TOTP code during setup, encrypt secret, and return 10 one-time recovery codes."""
    mfa_rec = db.query(MfaTotp).filter(MfaTotp.user_id == auth.user.id).first()
    if mfa_rec and mfa_rec.confirmed_at is None:
        pending_secret = decrypt_mfa_secret(mfa_rec.secret_ciphertext)
        if req.secret.strip() != pending_secret:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="MFA secret does not match active setup session.")

    if not verify_totp(req.secret, req.code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid TOTP verification code.")

    plain_codes, hashed_codes = generate_recovery_codes(10)
    encrypted_secret = encrypt_mfa_secret(req.secret)

    mfa_rec = db.query(MfaTotp).filter(MfaTotp.user_id == auth.user.id).first()
    if not mfa_rec:
        mfa_rec = MfaTotp(
            user_id=auth.user.id,
            secret_ciphertext=encrypted_secret,
            confirmed_at=datetime.utcnow(),
            recovery_code_hashes=hashed_codes,
        )
        db.add(mfa_rec)
    else:
        mfa_rec.secret_ciphertext = encrypted_secret
        mfa_rec.confirmed_at = datetime.utcnow()
        mfa_rec.recovery_code_hashes = hashed_codes

    log_auth_event(db=db, event="mfa_enabled", user_id=auth.user.id, tenant_id=auth.tenant.id if auth.tenant else None)
    db.commit()

    return {
        "status": "success",
        "message": "MFA enabled successfully. Store your recovery codes in a safe place.",
        "recovery_codes": plain_codes,
    }


@router.post("/mfa/disable")
def mfa_disable(
    req: MfaDisableRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    """Disable MFA after confirming password and current TOTP code."""
    is_valid, _ = verify_password(req.password, auth.user.password_hash)
    if not is_valid:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid password.")

    mfa_rec = db.query(MfaTotp).filter(MfaTotp.user_id == auth.user.id, MfaTotp.confirmed_at.isnot(None)).first()
    if mfa_rec:
        if not req.code:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current TOTP code is required to disable MFA.")
        plain_secret = decrypt_mfa_secret(mfa_rec.secret_ciphertext)
        if not verify_totp(plain_secret, req.code):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid TOTP verification code.")

    db.query(MfaTotp).filter(MfaTotp.user_id == auth.user.id).delete()
    log_auth_event(db=db, event="mfa_disabled", user_id=auth.user.id, tenant_id=auth.tenant.id if auth.tenant else None)
    db.commit()

    return {"status": "success", "message": "MFA disabled successfully."}


class ProfileUpdateRequest(BaseModel):
    display_name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    chat_preferences: Optional[Dict[str, Any]] = None


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class PersonalLLMSettingsRequest(BaseModel):
    provider: Optional[str] = None
    model: Optional[str] = None
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    clear_api_key: bool = False


class PersonalLLMTestRequest(BaseModel):
    provider: str = "gemini"
    model: Optional[str] = None
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    use_saved_key: bool = False


@router.patch("/me")
def update_profile(
    req: ProfileUpdateRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    if req.display_name is not None and req.display_name.strip():
        auth.user.display_name = req.display_name.strip()[:100]
    if req.chat_preferences is not None:
        prefs = dict(getattr(auth.user, "preferences", None) or {})
        prefs["chat_preferences"] = {
            "response_style": req.chat_preferences.get("response_style", "balanced"),
            "auto_expand_citations": bool(req.chat_preferences.get("auto_expand_citations", False)),
        }
        auth.user.preferences = prefs
    db.commit()
    db.refresh(auth.user)
    return {
        "display_name": auth.user.display_name,
        "chat_preferences": (
            auth.user.preferences.get("chat_preferences", {})
            if isinstance(getattr(auth.user, "preferences", None), dict)
            else {}
        ),
    }


@router.post("/change-password")
def change_password(
    req: ChangePasswordRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    is_valid, _ = verify_password(req.current_password, auth.user.password_hash)
    if not is_valid:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect.")
    pwd_err = validate_password_strength(req.new_password, email=auth.user.email)
    if pwd_err:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=pwd_err)
    auth.user.password_hash = hash_password(req.new_password)
    log_auth_event(db=db, event="password_changed", user_id=auth.user.id, tenant_id=auth.tenant.id if auth.tenant else None)
    db.commit()
    return {"status": "success", "message": "Password updated successfully."}


@router.get("/me/llm-settings")
def get_personal_llm_settings(auth: AuthContext = Depends(get_current_auth)):
    prefs = getattr(auth.user, "preferences", None) or {}
    return {"llm": serialize_llm_config(prefs if isinstance(prefs, dict) else {}, fallback_model=config.GEMINI_MODEL)}


@router.put("/me/llm-settings")
def update_personal_llm_settings(
    req: PersonalLLMSettingsRequest,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
):
    cur_prefs = dict(getattr(auth.user, "preferences", None) or {})
    try:
        updated_prefs = apply_llm_config_update(
            cur_prefs,
            provider=req.provider,
            model=req.model,
            api_key=req.api_key,
            base_url=req.base_url,
            clear_api_key=req.clear_api_key,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    auth.user.preferences = updated_prefs
    db.commit()
    db.refresh(auth.user)
    return {"llm": serialize_llm_config(updated_prefs, fallback_model=config.GEMINI_MODEL)}


@router.post("/me/llm-settings/test")
def test_personal_llm_settings(
    req: PersonalLLMTestRequest,
    auth: AuthContext = Depends(get_current_auth),
):
    stored_enc = None
    if req.use_saved_key:
        prefs = getattr(auth.user, "preferences", None) or {}
        stored_enc = (prefs.get("llm") or {}).get("api_key_encrypted") if isinstance(prefs, dict) else None
    try:
        return test_llm_connection(
            provider=req.provider,
            model_name=req.model,
            api_key=req.api_key,
            base_url=req.base_url,
            stored_encrypted_key=stored_enc,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


# ── Canonical /auth Alias Router ──────────────────────────────────────────────
# Mirrors all /api/v1/auth routes to /auth to satisfy Stage 1 specification
canonical_router = APIRouter(prefix="/auth", tags=["auth"])
for route in router.routes:
    if isinstance(route, APIRoute):
        sub_path = route.path[len("/api/v1/auth"):] if route.path.startswith("/api/v1/auth") else route.path
        canonical_router.add_api_route(
            sub_path,
            route.endpoint,
            methods=list(route.methods),
            response_model=route.response_model,
            status_code=route.status_code,
            dependencies=route.dependencies,
            tags=route.tags,
            summary=route.summary,
            description=route.description,
            name=f"canonical_{route.name}",
        )
