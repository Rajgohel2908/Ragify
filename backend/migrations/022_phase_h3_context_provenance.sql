-- migrations/022_phase_h3_context_provenance.sql
-- Phase H3: Chunk structure, section boundaries, origin provenance, and chunker version tracking.

ALTER TABLE index_runs ADD COLUMN IF NOT EXISTS chunker_version TEXT NOT NULL DEFAULT 'chunker-v1';

ALTER TABLE chunks ADD COLUMN IF NOT EXISTS source_version INTEGER NOT NULL DEFAULT 1;
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS section_id TEXT NULL;
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS heading_path TEXT NULL;
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS origin TEXT NOT NULL DEFAULT 'native_text';
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS origin_confidence DOUBLE PRECISION NULL;
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS chunker_version TEXT NOT NULL DEFAULT 'chunker-v1';

CREATE INDEX IF NOT EXISTS idx_chunks_section_lookup
    ON chunks (index_run_id, source_id, source_version, section_id)
    WHERE section_id IS NOT NULL;
