-- migrations/down/021_phase_h0_traces.down.sql
-- Phase H0 reversible rollback: drop query_traces table and its indexes/RLS policy.

DROP POLICY IF EXISTS tenant_isolation_policy ON query_traces;
DROP INDEX IF EXISTS ix_query_traces_created_at;
DROP INDEX IF EXISTS ix_query_traces_final_status;
DROP INDEX IF EXISTS ix_query_traces_query_id;
DROP INDEX IF EXISTS ix_query_traces_trace_id;
DROP INDEX IF EXISTS ix_query_traces_tenant_id;
DROP TABLE IF EXISTS query_traces;
