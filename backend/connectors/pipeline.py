"""
backend/connectors/pipeline.py — Connector Synchronization Pipeline.

Manages data ingestion from external connectors into Ragify:
- Decrypts connector credentials in-memory for the run duration only
- Streams rows in chunks under read-only transaction
- Creates immutable SourceVersion per sync run
- Computes granular diff statistics ({added, changed, removed, unchanged})
- Marks upstream deleted records as status='excluded' in the new version
- Stores as_of timestamp on the version
- Enforces max_rows_per_table limit safely
- Emits connector audit events
"""

from datetime import datetime, timezone
import json
import logging
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import text

from db import (
    Connector, ConnectorAudit, Record, Source, SourceVersion, SpaceSource, SyncRun,
    describe_exception_safely, new_error_reference,
)
from vault.keys import decrypt_secret
from .base import CanonicalRow, SyncDiffStats
from .postgres.connector import PostgresConnector

logger = logging.getLogger("locus.connectors.pipeline")


def run_connector_sync(
    db: Session,
    tenant_id: int,
    connector_id: int,
    actor_user_id: Optional[int] = None,
) -> Tuple[SyncRun, SyncDiffStats]:
    """
    Execute a full sync for a connector.
    Produces an immutable new version for each configured table.
    """
    # 1. Fetch connector record
    connector = db.query(Connector).filter(
        Connector.id == connector_id,
        Connector.tenant_id == tenant_id,
    ).first()
    if not connector:
        raise ValueError(f"Connector {connector_id} not found for tenant {tenant_id}")

    # 2. Create sync run tracking record
    sync_run = SyncRun(
        connector_id=connector.id,
        tenant_id=tenant_id,
        status="running",
        started_at=datetime.now(timezone.utc),
        stats={"added": 0, "changed": 0, "removed": 0, "unchanged": 0},
    )
    db.add(sync_run)
    db.commit()
    db.refresh(sync_run)

    # Decrypt credentials in-memory
    try:
        db_password = decrypt_secret(
            db,
            tenant_id=tenant_id,
            connector_id=connector.id,
            purpose="db_password",
            ciphertext=bytes(connector.secret_ciphertext),
            nonce=bytes(connector.secret_nonce),
        )
    except Exception as e:
        logger.error(
            "Sync run %s failed: credentials decryption failed (%s)",
            sync_run.id, describe_exception_safely(e),
        )
        sync_run.status = "failed"
        sync_run.error = "Credentials decryption failed (vault authentication error)"
        sync_run.finished_at = datetime.now(timezone.utc)
        db.commit()
        raise ValueError(sync_run.error)

    try:
        from .registry import get_connector_impl
        impl = get_connector_impl(connector.type)
    except ValueError as e:
        error_msg = str(e)
        sync_run.status = "failed"
        sync_run.error = error_msg
        sync_run.finished_at = datetime.now(timezone.utc)
        db.commit()
        raise ValueError(error_msg)

    cfg = connector.config or {}
    selected_tables: List[str] = cfg.get("selected_tables") or cfg.get("tables") or []

    if not selected_tables:
        sync_run.status = "success"
        sync_run.finished_at = datetime.now(timezone.utc)
        sync_run.error = "No tables selected in connector configuration"
        db.commit()
        return sync_run, SyncDiffStats()

    total_stats = SyncDiffStats()
    created_version_ids: List[int] = []
    table_errors: List[str] = []

    try:
        for full_table_name in selected_tables:
            table_stats = SyncDiffStats()
            clean_name = full_table_name.strip()

            try:

                # 3. Locate or create logical Source
                source = db.query(Source).filter(
                    Source.tenant_id == tenant_id,
                    Source.source_type == "connector",
                    Source.name == f"{connector.name}: {clean_name}",
                ).first()

                if not source:
                    source = Source(
                        tenant_id=tenant_id,
                        source_type="connector",
                        name=f"{connector.name}: {clean_name}",
                        origin=f"postgres://{cfg.get('host')}:{cfg.get('port', 5432)}/{cfg.get('database')}/{clean_name}",
                    )
                    db.add(source)
                    db.commit()
                    db.refresh(source)

                    # Link source to space if space_id specified on connector
                    if connector.space_id:
                        existing_link = db.query(SpaceSource).filter(
                            SpaceSource.space_id == connector.space_id,
                            SpaceSource.source_id == source.id,
                        ).first()
                        if not existing_link:
                            db.add(SpaceSource(
                                tenant_id=tenant_id,
                                space_id=connector.space_id,
                                source_id=source.id,
                            ))
                            db.commit()

                # 4. Determine next version number
                latest_version = db.query(SourceVersion).filter(
                    SourceVersion.source_id == source.id,
                ).order_by(SourceVersion.version_no.desc()).first()

                if latest_version:
                    next_version_no = latest_version.version_no + 1
                    parent_version_no = latest_version.version_no
                    # Load previous version active records for diff calculation
                    prev_records = db.query(Record).filter(
                        Record.source_id == source.id,
                        Record.version_no == latest_version.version_no,
                        Record.status == "active",
                    ).all()
                    prev_record_map = {
                        (r.metadata_ or {}).get("record_key", str(r.row_index)): (
                            (r.metadata_ or {}).get("row_hash", ""),
                            r.data,
                        )
                        for r in prev_records
                    }
                else:
                    next_version_no = 1
                    parent_version_no = None
                    prev_record_map = {}

                seen_keys = set()
                row_idx = 0

                # 5. Stream chunks from database
                for chunk in impl.fetch_table(
                    config=cfg,
                    credentials={"password": db_password},
                    table_name=clean_name,
                    chunk_size=500,
                ):
                    for row in chunk:
                        row_idx += 1
                        key = row.record_key
                        h = row.row_hash
                        seen_keys.add(key)

                        if key not in prev_record_map:
                            table_stats.added += 1
                            rec_status = "active"
                        else:
                            prev_hash, _ = prev_record_map[key]
                            if h != prev_hash:
                                table_stats.changed += 1
                                rec_status = "active"
                            else:
                                table_stats.unchanged += 1
                                rec_status = "active"

                        rec = Record(
                            tenant_id=tenant_id,
                            source_id=source.id,
                            row_index=row_idx,
                            data=row.data,
                            version_no=next_version_no,
                            status=rec_status,
                            metadata_={
                                "record_key": key,
                                "row_hash": h,
                                "connector_id": connector.id,
                                "sync_run_id": sync_run.id,
                            },
                        )
                        db.add(rec)
                        if row_idx % 500 == 0:
                            db.flush()

                # 6. Any row present in previous version but not seen now was deleted upstream
                for prev_key, (prev_hash, prev_data) in prev_record_map.items():
                    if prev_key not in seen_keys:
                        row_idx += 1
                        table_stats.removed += 1
                        del_rec = Record(
                            tenant_id=tenant_id,
                            source_id=source.id,
                            row_index=row_idx,
                            data=prev_data,
                            version_no=next_version_no,
                            status="excluded",
                            metadata_={
                                "record_key": prev_key,
                                "row_hash": prev_hash,
                                "connector_id": connector.id,
                                "sync_run_id": sync_run.id,
                                "reason": "deleted_upstream",
                            },
                        )
                        db.add(del_rec)

                db.commit()

                # 7. Create immutable SourceVersion record
                now_iso = datetime.now(timezone.utc).isoformat()
                s_ver = SourceVersion(
                    tenant_id=tenant_id,
                    source_id=source.id,
                    version_no=next_version_no,
                    parent_version=parent_version_no,
                    note=f"Sync run #{sync_run.id} from connector '{connector.name}'",
                    profile={
                        "as_of": now_iso,
                        "table_name": clean_name,
                        "stats": table_stats.to_dict(),
                        "total_rows": row_idx,
                    },
                )
                db.add(s_ver)
                db.commit()
                db.refresh(s_ver)
                created_version_ids.append(s_ver.id)

                # 8. Register in semantic catalog (default access_class='private')
                try:
                    from semantic.catalog import auto_register_source_table, get_semantic_table
                    existing_sem = get_semantic_table(db, tenant_id, clean_name)
                    if not existing_sem:
                        first_rec = db.query(Record.data).filter(
                            Record.source_id == source.id,
                            Record.version_no == next_version_no,
                            Record.status == "active"
                        ).first()
                        col_specs = [{"name": k} for k in (first_rec[0].keys() if first_rec and first_rec[0] else [])]
                        auto_register_source_table(db, tenant_id, source.id, clean_name, columns=col_specs)
                except Exception as e:
                    logger.warning(
                        "Failed to auto-register semantic table %s: %s",
                        clean_name, describe_exception_safely(e),
                    )

                # 9. Auto-index synced rows into pgvector so Workspace Chat & Assistants can search immediately
                try:
                    from db import set_tenant_context
                    from routers.indexing import perform_indexing
                    set_tenant_context(db, tenant_id)
                    perform_indexing(
                        db=db,
                        source_id=source.id,
                        version=next_version_no,
                    )
                except Exception as idx_err:
                    # No exc_info / str(): SQLAlchemy messages embed bound row content.
                    idx_ref = new_error_reference()
                    logger.warning(
                        "Auto-indexing synced table %s failed [ref=%s]: %s",
                        clean_name, idx_ref, describe_exception_safely(idx_err),
                    )

                logger.info(
                    "Synced table %s (connector=%s, db_user=%s): rows=%s added=%s changed=%s",
                    clean_name, connector.id, cfg.get("user"), row_idx, table_stats.added, table_stats.changed,
                )
                print(f"[SYNC] connector={connector.id} db_user={cfg.get('user')} table={clean_name} rows={row_idx} added={table_stats.added}")

                total_stats.added += table_stats.added
                total_stats.changed += table_stats.changed
                total_stats.removed += table_stats.removed
                total_stats.unchanged += table_stats.unchanged

            except Exception as table_err:
                db.rollback()
                # Stored on the sync run, sent to webhooks and returned by the API:
                # never the raw exception text (client-DB values, bound parameters).
                tbl_ref = new_error_reference()
                logger.warning(
                    "Skipping table %s during sync for connector %s [ref=%s]: %s",
                    clean_name, connector_id, tbl_ref, describe_exception_safely(table_err),
                )
                table_errors.append(f"{clean_name}: sync failed (reference {tbl_ref})")
                continue

        if table_errors and len(table_errors) == len(selected_tables):
            raise RuntimeError("; ".join(table_errors))

        # 8. Mark sync run completed successfully
        sync_run.status = "success"
        sync_run.finished_at = datetime.now(timezone.utc)
        sync_run.stats = total_stats.to_dict()
        sync_run.source_version_ids = created_version_ids
        if table_errors:
            sync_run.error = "Skipped inaccessible tables: " + "; ".join(table_errors)
        connector.last_sync_at = datetime.now(timezone.utc)

        # Audit event
        audit = ConnectorAudit(
            tenant_id=tenant_id,
            connector_id=connector.id,
            event="sync_completed",
            actor_user_id=actor_user_id,
            details={
                "sync_run_id": sync_run.id,
                "stats": total_stats.to_dict(),
                "tables_count": len(selected_tables),
            },
        )
        db.add(audit)
        db.commit()

        return sync_run, total_stats

    except Exception as e:
        db.rollback()
        ref = new_error_reference()
        # RuntimeError raised above already carries only sanitized per-table summaries.
        safe_error = (
            str(e) if (isinstance(e, RuntimeError) and table_errors and str(e) == "; ".join(table_errors))
            else f"Sync failed. Reference: {ref}"
        )
        logger.error(
            "Sync failed for connector %s [ref=%s]: %s",
            connector.id, ref, describe_exception_safely(e),
        )
        sync_run.status = "failed"
        sync_run.error = safe_error
        sync_run.finished_at = datetime.now(timezone.utc)
        db.commit()

        audit = ConnectorAudit(
            tenant_id=tenant_id,
            connector_id=connector.id,
            event="sync_failed",
            actor_user_id=actor_user_id,
            details={"sync_run_id": sync_run.id, "error": safe_error, "error_ref": ref},
        )
        db.add(audit)
        db.commit()
        try:
            from routers.tenants import dispatch_tenant_webhooks
            dispatch_tenant_webhooks(
                db, tenant_id, "sync_failed",
                {"connector_id": connector.id, "error": safe_error, "error_ref": ref},
            )
        except Exception:
            pass
        db.commit()
        raise
