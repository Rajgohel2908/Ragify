-- migrations/down/025_phase_h8_online_loop.down.sql
-- Revert Phase H8: drop trace_id feedback linkage and failure inbox columns/indexes.

DROP INDEX IF EXISTS ix_query_traces_inbox;
ALTER TABLE query_traces DROP COLUMN IF EXISTS promoted_eval_item_id;
ALTER TABLE query_traces DROP COLUMN IF EXISTS inbox_status;

DROP INDEX IF EXISTS ix_query_feedback_trace_id;
ALTER TABLE query_feedback DROP COLUMN IF EXISTS trace_id;
