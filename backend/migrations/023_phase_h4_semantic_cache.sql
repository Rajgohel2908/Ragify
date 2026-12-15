-- migrations/023_phase_h4_semantic_cache.sql
-- Phase H4: Scoped, version-pinned, entity-guarded semantic cache with exact-match tier & TTL.

ALTER TABLE semantic_cache ADD COLUMN IF NOT EXISTS normalized_question TEXT NULL;
ALTER TABLE semantic_cache ADD COLUMN IF NOT EXISTS scope_hash TEXT NULL;
ALTER TABLE semantic_cache ADD COLUMN IF NOT EXISTS kb_version TEXT NULL;
ALTER TABLE semantic_cache ADD COLUMN IF NOT EXISTS pipeline_config_version TEXT NOT NULL DEFAULT 'default';
ALTER TABLE semantic_cache ADD COLUMN IF NOT EXISTS answer_language TEXT NOT NULL DEFAULT 'en';
ALTER TABLE semantic_cache ADD COLUMN IF NOT EXISTS verified BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE semantic_cache ADD COLUMN IF NOT EXISTS entity_signature JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE semantic_cache ADD COLUMN IF NOT EXISTS expires_at TIMESTAMP WITHOUT TIME ZONE NULL;

CREATE INDEX IF NOT EXISTS ix_semantic_cache_h4_lookup
    ON semantic_cache (tenant_id, scope_hash, kb_version, pipeline_config_version, answer_language, expires_at);

CREATE INDEX IF NOT EXISTS ix_semantic_cache_exact_norm
    ON semantic_cache (tenant_id, scope_hash, normalized_question);
