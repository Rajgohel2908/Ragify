"""
backend/auth/session.py — Opaque token sessions with CSRF double-submit protection.

Sessions are backed by SHA-256 hashes in PostgreSQL.
Cookies are HttpOnly, SameSite=Lax with idle timeout and absolute lifetime.
"""

import hashlib
import secrets
from datetime import datetime, timedelta
from typing import Optional, Tuple
from fastapi import Request, Response
from sqlalchemy.orm import Session

import config
from db import SessionRecord, User, Membership


def hash_token(raw_token: str) -> str:
    """Hash raw token using SHA-256."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_session_credentials() -> Tuple[str, str, str, str]:
    """
    Generate opaque raw tokens and their SHA-256 hashes.
    Returns: (raw_session_token, session_token_hash, raw_csrf_token, csrf_token_hash)
    """
    # 32 random bytes -> 43 characters base64 URL safe string
    raw_session_token = secrets.token_urlsafe(32)
    session_token_hash = hash_token(raw_session_token)

    raw_csrf_token = secrets.token_urlsafe(32)
    csrf_token_hash = hash_token(raw_csrf_token)

    return raw_session_token, session_token_hash, raw_csrf_token, csrf_token_hash


def create_session(
    db: Session,
    user_id: int,
    tenant_id: Optional[int] = None,
    ip: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> Tuple[SessionRecord, str, str]:
    """
    Create a new session record in DB and return (session_record, raw_session_token, raw_csrf_token).
    """
    raw_session, session_hash, raw_csrf, csrf_hash = generate_session_credentials()
    now = datetime.utcnow()
    idle_expires = now + timedelta(seconds=config.LOCUS_SESSION_IDLE_TIMEOUT_SECS)
    abs_expires = now + timedelta(seconds=config.LOCUS_SESSION_ABSOLUTE_LIFETIME_SECS)

    session_rec = SessionRecord(
        user_id=user_id,
        tenant_id=tenant_id,
        token_hash=session_hash,
        csrf_token_hash=csrf_hash,
        created_at=now,
        last_seen_at=now,
        idle_expires_at=idle_expires,
        expires_at=abs_expires,
        ip=ip,
        user_agent=user_agent,
        revoked_at=None,
    )
    db.add(session_rec)
    db.commit()
    db.refresh(session_rec)
    return session_rec, raw_session, raw_csrf


def get_session_by_raw_token(db: Session, raw_token: str) -> Optional[SessionRecord]:
    """
    Validate session token:
    1. Check hash exists in DB.
    2. Check not revoked.
    3. Check absolute lifetime.
    4. Check idle timeout.
    5. Throttle update last_seen_at & slide idle_expires_at.
    """
    if not raw_token:
        return None

    token_hash = hash_token(raw_token)
    session_rec = (
        db.query(SessionRecord)
        .filter(SessionRecord.token_hash == token_hash)
        .first()
    )

    if not session_rec:
        return None

    if session_rec.revoked_at is not None:
        return None

    now = datetime.utcnow()

    # Check absolute lifetime
    if now > session_rec.expires_at:
        session_rec.revoked_at = now
        db.commit()
        return None

    # Check idle lifetime
    if now > session_rec.idle_expires_at:
        session_rec.revoked_at = now
        db.commit()
        return None

    # Throttled touch of last_seen_at to minimize DB writes
    time_since_seen = (now - session_rec.last_seen_at).total_seconds()
    if time_since_seen > config.LOCUS_SESSION_TOUCH_INTERVAL_SECS:
        session_rec.last_seen_at = now
        session_rec.idle_expires_at = now + timedelta(seconds=config.LOCUS_SESSION_IDLE_TIMEOUT_SECS)
        db.commit()

    return session_rec


def revoke_session(db: Session, session_rec: SessionRecord) -> None:
    """Revoke a specific session."""
    session_rec.revoked_at = datetime.utcnow()
    db.commit()


def revoke_all_user_sessions(db: Session, user_id: int) -> None:
    """Revoke all active sessions for a user (e.g. after password reset)."""
    now = datetime.utcnow()
    db.query(SessionRecord).filter(
        SessionRecord.user_id == user_id,
        SessionRecord.revoked_at.is_(None),
    ).update({"revoked_at": now})
    db.commit()


def set_auth_cookies(
    response: Response,
    raw_session_token: str,
    raw_csrf_token: str,
    is_secure: bool = False,
) -> None:
    """
    Set HttpOnly session cookie and readable CSRF token cookie.
    If is_secure or LOCUS_COOKIE_SECURE is true, marks cookies as Secure.
    """
    secure = is_secure or config.LOCUS_COOKIE_SECURE
    cookie_name = config.LOCUS_SESSION_COOKIE_NAME

    # When served over HTTPS with Secure flag, prefix with __Host- if desired,
    # or keep standard name for cross-platform compatibility
    response.set_cookie(
        key=cookie_name,
        value=raw_session_token,
        httponly=True,
        samesite="lax",
        secure=secure,
        path="/",
        max_age=config.LOCUS_SESSION_ABSOLUTE_LIFETIME_SECS,
    )

    # CSRF cookie is NOT HttpOnly so frontend SPA can read it and send X-Locus-CSRF
    response.set_cookie(
        key=config.LOCUS_CSRF_COOKIE_NAME,
        value=raw_csrf_token,
        httponly=False,
        samesite="lax",
        secure=secure,
        path="/",
        max_age=config.LOCUS_SESSION_ABSOLUTE_LIFETIME_SECS,
    )


def clear_auth_cookies(response: Response, is_secure: bool = False) -> None:
    """Clear session and CSRF cookies."""
    secure = is_secure or config.LOCUS_COOKIE_SECURE
    response.delete_cookie(
        key=config.LOCUS_SESSION_COOKIE_NAME,
        path="/",
        samesite="lax",
        secure=secure,
    )
    response.delete_cookie(
        key=config.LOCUS_CSRF_COOKIE_NAME,
        path="/",
        samesite="lax",
        secure=secure,
    )
