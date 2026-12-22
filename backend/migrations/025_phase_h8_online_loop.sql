-- migrations/025_phase_h8_online_loop.sql
-- Phase H8: Online feedback trace_id linkage and failure inbox triage/promotion tracking.

ALTER TABLE query_feedback ADD COLUMN IF NOT EXISTS trace_id VARCHAR(64) NULL;
CREATE INDEX IF NOT EXISTS ix_query_feedback_trace_id
    ON query_feedback (trace_id)
    WHERE trace_id IS NOT NULL;

ALTER TABLE query_traces ADD COLUMN IF NOT EXISTS inbox_status VARCHAR(32) NOT NULL DEFAULT 'open';
ALTER TABLE query_traces ADD COLUMN IF NOT EXISTS promoted_eval_item_id INTEGER NULL REFERENCES eval_items(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS ix_query_traces_inbox
    ON query_traces (tenant_id, final_status, inbox_status, created_at DESC);
