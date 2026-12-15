-- migrations/down/023_phase_h4_semantic_cache.down.sql
-- Reverses Phase H4 semantic cache columns and indexes cleanly.

DROP INDEX IF EXISTS ix_semantic_cache_exact_norm;
DROP INDEX IF EXISTS ix_semantic_cache_h4_lookup;

ALTER TABLE semantic_cache DROP COLUMN IF EXISTS expires_at;
ALTER TABLE semantic_cache DROP COLUMN IF EXISTS entity_signature;
ALTER TABLE semantic_cache DROP COLUMN IF EXISTS verified;
ALTER TABLE semantic_cache DROP COLUMN IF EXISTS answer_language;
ALTER TABLE semantic_cache DROP COLUMN IF EXISTS pipeline_config_version;
ALTER TABLE semantic_cache DROP COLUMN IF EXISTS kb_version;
ALTER TABLE semantic_cache DROP COLUMN IF EXISTS scope_hash;
ALTER TABLE semantic_cache DROP COLUMN IF EXISTS normalized_question;
