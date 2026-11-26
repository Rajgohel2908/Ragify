"""
backend/auth/limiter.py — Brute-force and rate-limiting protections.

Tracks per-account failed login attempts and applies exponential backoff lockout.
Tracks per-IP login attempts in a sliding memory window.
"""

from collections import defaultdict
from datetime import datetime, timedelta
import threading
from typing import Optional, Tuple
from sqlalchemy.orm import Session

import config
from db import User

# In-memory sliding window IP attempt tracking (thread-safe)
_ip_lock = threading.Lock()
_ip_attempts = defaultdict(list)  # ip -> list of timestamps


def record_ip_attempt(ip: str) -> None:
    """Record an authentication request timestamp for an IP."""
    if not ip:
        return
    now = datetime.utcnow()
    with _ip_lock:
        cutoff = now - timedelta(seconds=60)
        _ip_attempts[ip] = [ts for ts in _ip_attempts[ip] if ts > cutoff]
        _ip_attempts[ip].append(now)


def is_ip_rate_limited(ip: str, max_requests_per_minute: int = 30) -> bool:
    """Check if an IP has exceeded the allowed request threshold within 60 seconds."""
    if not ip:
        return False
    now = datetime.utcnow()
    with _ip_lock:
        cutoff = now - timedelta(seconds=60)
        recent = [ts for ts in _ip_attempts[ip] if ts > cutoff]
        _ip_attempts[ip] = recent
        return len(recent) > max_requests_per_minute


def check_account_lockout(user: User) -> Tuple[bool, Optional[int]]:
    """
    Check if a user account is locked.
    Returns: (is_locked, seconds_remaining)
    """
    if not user.locked_until:
        return False, None

    now = datetime.utcnow()
    if now < user.locked_until:
        remaining = int((user.locked_until - now).total_seconds())
        return True, max(1, remaining)

    # Lockout expired; reset lock
    user.locked_until = None
    return False, None


def record_failed_login(db: Session, user: User) -> int:
    """
    Increment failed login count for user and calculate lockout if threshold reached.
    Returns the updated failed_login_count.
    """
    user.failed_login_count += 1
    now = datetime.utcnow()

    if user.failed_login_count >= config.LOCUS_MAX_FAILED_LOGIN_ATTEMPTS:
        excess = user.failed_login_count - config.LOCUS_MAX_FAILED_LOGIN_ATTEMPTS
        multiplier = 2 ** min(excess, 6)  # Cap exponential backoff to 2^6 = 64x
        lockout_secs = config.LOCUS_ACCOUNT_LOCKOUT_BASE_SECS * multiplier
        user.locked_until = now + timedelta(seconds=lockout_secs)

    db.commit()
    return user.failed_login_count


def reset_failed_login(db: Session, user: User) -> None:
    """Reset failed login count and lockout timestamp on successful authentication."""
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = datetime.utcnow()
    db.commit()
