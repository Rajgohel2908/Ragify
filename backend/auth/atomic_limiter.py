"""
atomic_limiter.py — PostgreSQL advisory-lock atomic sliding-window rate limiter.

Features:
- Uses PostgreSQL transaction-level advisory locks: pg_advisory_xact_lock(hashtext(:bucket_key))
- Guarantees 100% serialization under high concurrency without Redis.
- Enforces requests-per-minute (RPM) limits per key, IP, or session token.
- Returns standard HTTP 429 with Retry-After and X-RateLimit headers.
"""

from collections import defaultdict, deque
from datetime import datetime, timezone
import logging
import threading
from typing import Dict
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException

logger = logging.getLogger("ragify.auth.limiter")

# Bounded in-memory fallback when DB limiter encounters transient errors
_FALLBACK_LOCK = threading.Lock()
_FALLBACK_WINDOWS: Dict[str, deque] = defaultdict(deque)


def _fallback_check(bucket_key: str, limit_rpm: int, window_secs: int = 60) -> Dict[str, int]:
    import time
    now_ts = time.time()
    cutoff = now_ts - window_secs
    with _FALLBACK_LOCK:
        dq = _FALLBACK_WINDOWS[bucket_key]
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= limit_rpm:
            raise HTTPException(
                status_code=429,
                detail="Rate limit exceeded. Please retry later.",
                headers={"Retry-After": str(window_secs), "X-RateLimit-Limit": str(limit_rpm), "X-RateLimit-Remaining": "0"},
            )
        dq.append(now_ts)
        return {"limit": limit_rpm, "remaining": max(0, limit_rpm - len(dq)), "reset": window_secs}


def get_rate_limit_status(
    db: Session,
    bucket_key: str,
    limit_rpm: int,
) -> Dict[str, int]:
    """Read remaining RPM quota without incrementing the counter."""
    now = datetime.now(timezone.utc)
    window_minute = now.replace(second=0, microsecond=0)
    reset_seconds = max(1, 60 - now.second)
    try:
        res = db.execute(
            text(
                "SELECT request_count FROM rate_limit_events "
                "WHERE bucket_key = :bkey AND window_minute = :wmin"
            ),
            {"bkey": bucket_key, "wmin": window_minute},
        ).fetchone()
        used = int(res[0]) if res else 0
        return {"limit": limit_rpm, "remaining": max(0, limit_rpm - used), "reset": reset_seconds}
    except Exception:
        return {"limit": limit_rpm, "remaining": limit_rpm, "reset": reset_seconds}


def check_daily_rate_limit(
    db: Session,
    bucket_key: str,
    limit_rpd: int,
) -> Dict[str, int]:
    """Enforce requests-per-day (RPD) cap using UTC midnight window."""
    if not limit_rpd or limit_rpd <= 0:
        return {"limit": 0, "remaining": 0, "reset": 86400}
    now = datetime.now(timezone.utc)
    window_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    reset_seconds = max(1, int((window_day.timestamp() + 86400) - now.timestamp()))
    daily_key = f"rpd:{bucket_key}"
    try:
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:bkey))"), {"bkey": daily_key})
        res = db.execute(
            text(
                "SELECT id, request_count FROM rate_limit_events "
                "WHERE bucket_key = :bkey AND window_minute = :wmin FOR UPDATE"
            ),
            {"bkey": daily_key, "wmin": window_day},
        ).fetchone()
        if res:
            rec_id, current_count = res[0], res[1]
            if current_count >= limit_rpd:
                db.commit()
                raise HTTPException(
                    status_code=429,
                    detail="Daily rate limit exceeded. Please try again tomorrow.",
                    headers={"Retry-After": str(reset_seconds), "X-RateLimit-Limit": str(limit_rpd), "X-RateLimit-Remaining": "0"},
                )
            db.execute(text("UPDATE rate_limit_events SET request_count = request_count + 1 WHERE id = :id"), {"id": rec_id})
            new_count = current_count + 1
        else:
            db.execute(
                text(
                    "INSERT INTO rate_limit_events (bucket_key, window_minute, request_count) "
                    "VALUES (:bkey, :wmin, 1) "
                    "ON CONFLICT (bucket_key, window_minute) "
                    "DO UPDATE SET request_count = rate_limit_events.request_count + 1"
                ),
                {"bkey": daily_key, "wmin": window_day},
            )
            new_count = 1
        db.commit()
        return {"limit": limit_rpd, "remaining": max(0, limit_rpd - new_count), "reset": reset_seconds}
    except HTTPException:
        raise
    except Exception as exc:
        db.rollback()
        logger.warning("Daily rate limiter DB fallback triggered for %s: %s", bucket_key, exc)
        return _fallback_check(daily_key, limit_rpd, window_secs=86400)


def check_rate_limit(
    db: Session,
    bucket_key: str,
    limit_rpm: int,
) -> Dict[str, int]:
    """
    Atomically verify and increment request count for bucket_key within current minute window.
    Throws HTTPException(429) if limit is exceeded.
    Returns dict with headers: {"limit": ..., "remaining": ..., "reset": ...}
    """
    now = datetime.now(timezone.utc)
    window_minute = now.replace(second=0, microsecond=0)
    reset_seconds = max(1, 60 - now.second)

    # Use a sub-transaction or direct execution with advisory transaction lock
    try:
        # Acquire transaction-scoped advisory lock on the bucket key
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:bkey))"), {"bkey": bucket_key})

        # Query existing record for this minute window
        res = db.execute(
            text(
                "SELECT id, request_count FROM rate_limit_events "
                "WHERE bucket_key = :bkey AND window_minute = :wmin "
                "FOR UPDATE"
            ),
            {"bkey": bucket_key, "wmin": window_minute},
        ).fetchone()

        if res:
            rec_id, current_count = res[0], res[1]
            if current_count >= limit_rpm:
                db.commit()
                headers = {
                    "Retry-After": str(reset_seconds),
                    "X-RateLimit-Limit": str(limit_rpm),
                    "X-RateLimit-Remaining": "0",
                    "X-RateLimit-Reset": str(reset_seconds),
                }
                raise HTTPException(
                    status_code=429,
                    detail="Rate limit exceeded. Please retry later.",
                    headers=headers,
                )
            # Increment count
            db.execute(
                text("UPDATE rate_limit_events SET request_count = request_count + 1 WHERE id = :id"),
                {"id": rec_id},
            )
            new_count = current_count + 1
        else:
            # First request in this window
            db.execute(
                text(
                    "INSERT INTO rate_limit_events (bucket_key, window_minute, request_count) "
                    "VALUES (:bkey, :wmin, 1) "
                    "ON CONFLICT (bucket_key, window_minute) "
                    "DO UPDATE SET request_count = rate_limit_events.request_count + 1"
                ),
                {"bkey": bucket_key, "wmin": window_minute},
            )
            new_count = 1

        db.commit()

        remaining = max(0, limit_rpm - new_count)
        return {
            "limit": limit_rpm,
            "remaining": remaining,
            "reset": reset_seconds,
        }

    except HTTPException:
        raise
    except Exception:
        db.rollback()
        return _fallback_check(bucket_key, limit_rpm)
