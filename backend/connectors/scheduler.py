"""
backend/connectors/scheduler.py — Sync lock and scheduling coordination.

Uses PostgreSQL advisory locks to ensure no connector syncs concurrently with itself.
"""

import logging
from typing import Any, Dict, Optional
from sqlalchemy import text
from sqlalchemy.orm import Session

from .pipeline import run_connector_sync

logger = logging.getLogger("locus.connectors.scheduler")

# Base offset for connector advisory locks to prevent collision with other locks
_CONNECTOR_LOCK_OFFSET = 500_000


def _get_lock_id(connector_id: int) -> int:
    return _CONNECTOR_LOCK_OFFSET + (connector_id % 1_000_000)


def trigger_sync(
    db: Session,
    tenant_id: int,
    connector_id: int,
    actor_user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Trigger a sync for a connector with PostgreSQL advisory lock protection.
    If the connector is currently syncing, returns status='in_progress' immediately.
    """
    lock_id = _get_lock_id(connector_id)

    # 1. Attempt non-blocking advisory lock
    lock_result = db.execute(
        text("SELECT pg_try_advisory_lock(:lock_id)"),
        {"lock_id": lock_id},
    ).scalar()

    if not lock_result:
        logger.warning("Connector %s sync already in progress (advisory lock held).", connector_id)
        return {
            "status": "in_progress",
            "message": "A sync is already actively running for this connector.",
            "connector_id": connector_id,
        }

    try:
        sync_run, stats = run_connector_sync(
            db=db,
            tenant_id=tenant_id,
            connector_id=connector_id,
            actor_user_id=actor_user_id,
        )
        return {
            "status": "completed",
            "sync_run_id": sync_run.id,
            "stats": stats.to_dict(),
            "finished_at": sync_run.finished_at.isoformat() if sync_run.finished_at else None,
        }
    finally:
        # 2. Release advisory lock
        try:
            db.execute(
                text("SELECT pg_advisory_unlock(:lock_id)"),
                {"lock_id": lock_id},
            )
            db.commit()
        except Exception as e:
            logger.error("Failed releasing advisory lock %s: %s", lock_id, e)
