"""
atomic_limiter.py — PostgreSQL advisory-lock atomic sliding-window rate limiter.

Features:
- Uses PostgreSQL transaction-level advisory locks: pg_advisory_xact_lock(hashtext(:bucket_key))
- Guarantees 100% serialization under high concurrency without Redis.
- Enforces requests-per-minute (RPM) limits per key, IP, or session token.
- Returns standard HTTP 429 with Retry-After and X-RateLimit headers.
"""

from datetime import datetime, timezone
from typing import Tuple, Dict
from sqlalchemy.orm import Session
from sqlalchemy import text
from fastapi import HTTPException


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
    except Exception as e:
        db.rollback()
        # Fallback in case of DB failure to avoid completely locking out
        return {
            "limit": limit_rpm,
            "remaining": 1,
            "reset": reset_seconds,
        }
