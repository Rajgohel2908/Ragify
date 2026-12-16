-- migrations/024_phase_h7_infra_embeddings.sql
-- Phase H7: PostgreSQL FTS lexical index, multi-model embedding storage, and active model tracking.

-- 1. Source & IndexRun tracking for atomic model switch & rollback
ALTER TABLE sources ADD COLUMN IF NOT EXISTS active_embed_model TEXT NULL;
ALTER TABLE sources ADD COLUMN IF NOT EXISTS previous_embed_model TEXT NULL;
ALTER TABLE index_runs ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;

-- 2. Transactionally consistent PostgreSQL full-text search vector on chunks
-- Uses 'simple' dictionary to preserve English, Devanagari, Hinglish, and alphanumeric identifiers,
-- plus hyphen-stripped tokens so IDs like E-1007 match both 'e'/'-1007' and 'e1007'.
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS content_tsv TSVECTOR GENERATED ALWAYS AS (to_tsvector('simple', coalesce(heading_path, '') || ' ' || coalesce(content, '') || ' ' || replace(coalesce(content, ''), '-', ''))) STORED;
CREATE INDEX IF NOT EXISTS ix_chunks_content_tsv_gin ON chunks USING GIN (content_tsv);

-- 3. Per-model isolated vector storage (vectors from different models/dims are never mixed)
CREATE TABLE IF NOT EXISTS chunk_embeddings (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL DEFAULT 1 REFERENCES tenants(id) ON DELETE CASCADE,
    chunk_id INTEGER NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
    index_run_id INTEGER NOT NULL REFERENCES index_runs(id) ON DELETE CASCADE,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    embed_model TEXT NOT NULL,
    embed_dim INTEGER NOT NULL,
    embedding vector NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
    UNIQUE (chunk_id, embed_model)
);

CREATE INDEX IF NOT EXISTS ix_chunk_embeddings_lookup ON chunk_embeddings (tenant_id, index_run_id, embed_model, embed_dim);
CREATE INDEX IF NOT EXISTS ix_chunk_embeddings_source_model ON chunk_embeddings (source_id, embed_model);
CREATE INDEX IF NOT EXISTS ix_chunk_embeddings_minilm_384_hnsw ON chunk_embeddings USING hnsw ((embedding::vector(384)) vector_cosine_ops) WHERE embed_model = 'sentence-transformers/all-MiniLM-L6-v2' AND embed_dim = 384;

-- 4. Multi-tenant Row-Level Security matching chunks and query_traces
ALTER TABLE chunk_embeddings ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunk_embeddings FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON chunk_embeddings;
CREATE POLICY tenant_isolation_policy ON chunk_embeddings FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'locus_app') THEN GRANT SELECT, INSERT, UPDATE, DELETE ON chunk_embeddings TO locus_app; GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO locus_app; END IF; END $$;
