"""
backend/connectors/scheduler.py — Sync lock and scheduling coordination.

Uses SyncRun row-level state with stale-run recovery so no connector syncs
concurrently with itself and pooled DB sessions never leak advisory locks.
"""

from datetime import datetime, timedelta, timezone
import logging
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from db import SyncRun
from .pipeline import run_connector_sync

logger = logging.getLogger("locus.connectors.scheduler")

_STALE_SYNC_TIMEOUT = timedelta(minutes=30)


def trigger_sync(
    db: Session,
    tenant_id: int,
    connector_id: int,
    actor_user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Trigger a sync for a connector with SyncRun concurrency guard & stale recovery.
    If the connector is currently syncing, returns status='in_progress' immediately.
    """
    now = datetime.now(timezone.utc)
    active_runs = (
        db.query(SyncRun)
        .filter(
            SyncRun.connector_id == connector_id,
            SyncRun.tenant_id == tenant_id,
            SyncRun.status == "running",
        )
        .all()
    )

    still_running = False
    for run in active_runs:
        started = run.started_at
        if started and started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        if started and (now - started) > _STALE_SYNC_TIMEOUT:
            run.status = "failed"
            run.error = "Stale sync run recovered after timeout"
            run.finished_at = now
        else:
            still_running = True

    if any(r.status == "failed" for r in active_runs):
        db.commit()

    if still_running:
        logger.warning("Connector %s sync already in progress.", connector_id)
        return {
            "status": "in_progress",
            "message": "A sync is already actively running for this connector.",
            "connector_id": connector_id,
        }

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
