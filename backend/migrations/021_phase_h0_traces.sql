-- migrations/021_phase_h0_traces.sql
-- Phase H0: Complete per-query trace storage (observability only, additive schema).

CREATE TABLE IF NOT EXISTS query_traces (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL DEFAULT 1 REFERENCES tenants(id) ON DELETE CASCADE,
    trace_id VARCHAR(64) NOT NULL UNIQUE,
    query_id INTEGER NULL REFERENCES queries(id) ON DELETE SET NULL,
    raw_query TEXT NOT NULL,
    history_hash VARCHAR(64) NULL,
    condensed_query TEXT NULL,
    features JSONB NULL,
    route VARCHAR(64) NULL,
    route_reason TEXT NULL,
    cache_decision JSONB NULL,
    retrieved_chunks JSONB NULL,
    gate_inputs JSONB NULL,
    gate_decision VARCHAR(64) NULL,
    enrichment_chunk_ids JSONB NULL,
    final_prompt_chunk_ids JSONB NULL,
    model_name VARCHAR(128) NULL,
    model_params JSONB NULL,
    raw_llm_output TEXT NULL,
    verifier_results JSONB NULL,
    final_status VARCHAR(64) NOT NULL,
    latency_ms JSONB NULL,
    pipeline_config_id INTEGER NULL REFERENCES pipeline_configs(id) ON DELETE SET NULL,
    pipeline_config_version VARCHAR(64) NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_query_traces_tenant_id ON query_traces(tenant_id);
CREATE INDEX IF NOT EXISTS ix_query_traces_trace_id ON query_traces(trace_id);
CREATE INDEX IF NOT EXISTS ix_query_traces_query_id ON query_traces(query_id);
CREATE INDEX IF NOT EXISTS ix_query_traces_final_status ON query_traces(final_status);
CREATE INDEX IF NOT EXISTS ix_query_traces_created_at ON query_traces(created_at DESC);

ALTER TABLE query_traces ENABLE ROW LEVEL SECURITY;
ALTER TABLE query_traces FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON query_traces;
CREATE POLICY tenant_isolation_policy ON query_traces
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

DO $$ BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'locus_app') THEN
        GRANT SELECT, INSERT, UPDATE, DELETE ON query_traces TO locus_app;
        GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO locus_app;
    END IF;
END $$;
