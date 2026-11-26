"""
backend/auth/audit.py — Audit logging for authentication events.

Persists security-relevant actions to auth_events table.
Strictly strips secrets (tokens, passwords, TOTP codes, hashes) before storing.
"""

from datetime import datetime
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from db import AuthEvent

# Sensitive keys that must NEVER be persisted in details
SENSITIVE_KEYS = {
    "password",
    "password_hash",
    "token",
    "raw_token",
    "session_token",
    "csrf_token",
    "secret",
    "secret_ciphertext",
    "code",
    "totp_code",
    "recovery_code",
    "api_key",
}


def sanitize_details(details: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Recursively scrub secrets and credentials from details JSON."""
    if not details:
        return {}

    sanitized = {}
    for k, v in details.items():
        if any(sens in k.lower() for sens in SENSITIVE_KEYS):
            continue
        if isinstance(v, dict):
            sanitized[k] = sanitize_details(v)
        else:
            sanitized[k] = v
    return sanitized


def log_auth_event(
    db: Session,
    event: str,
    user_id: Optional[int] = None,
    tenant_id: Optional[int] = None,
    ip: Optional[str] = None,
    user_agent: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
) -> AuthEvent:
    """
    Log an authentication event to the database.
    Does not commit automatically to allow grouping within existing transactions,
    or caller can commit.
    """
    clean_details = sanitize_details(details)
    auth_event = AuthEvent(
        ts=datetime.utcnow(),
        tenant_id=tenant_id,
        user_id=user_id,
        event=event,
        ip=ip,
        user_agent=user_agent,
        details=clean_details,
    )
    db.add(auth_event)
    db.flush()
    return auth_event
