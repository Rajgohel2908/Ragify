-- migrations/down/024_phase_h7_infra_embeddings.down.sql
-- Revert Phase H7: drop model-isolated chunk_embeddings table, dynamic partial HNSW indexes,
-- PG FTS tsvector column + GIN index, and active_embed_model tracking columns.

DO $$ DECLARE idx RECORD; BEGIN FOR idx IN SELECT indexname FROM pg_indexes WHERE schemaname = 'public' AND tablename = 'chunk_embeddings' AND indexname LIKE 'ix_ce_hnsw_%' LOOP EXECUTE 'DROP INDEX IF EXISTS ' || quote_ident(idx.indexname); END LOOP; END $$;

DROP INDEX IF EXISTS ix_chunk_embeddings_minilm_384_hnsw;
DROP INDEX IF EXISTS ix_chunk_embeddings_source_model;
DROP INDEX IF EXISTS ix_chunk_embeddings_lookup;
DROP POLICY IF EXISTS tenant_isolation_policy ON chunk_embeddings;
DROP TABLE IF EXISTS chunk_embeddings CASCADE;

DROP INDEX IF EXISTS ix_chunks_content_tsv_gin;
ALTER TABLE chunks DROP COLUMN IF EXISTS content_tsv;

ALTER TABLE index_runs DROP COLUMN IF EXISTS is_active;
ALTER TABLE sources DROP COLUMN IF EXISTS previous_embed_model;
ALTER TABLE sources DROP COLUMN IF EXISTS active_embed_model;
