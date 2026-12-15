-- migrations/down/022_phase_h3_context_provenance.down.sql
-- Reverses Phase H3 chunk provenance and section structure columns cleanly.

DROP INDEX IF EXISTS idx_chunks_section_lookup;

ALTER TABLE chunks DROP COLUMN IF EXISTS chunker_version;
ALTER TABLE chunks DROP COLUMN IF EXISTS origin_confidence;
ALTER TABLE chunks DROP COLUMN IF EXISTS origin;
ALTER TABLE chunks DROP COLUMN IF EXISTS heading_path;
ALTER TABLE chunks DROP COLUMN IF EXISTS section_id;
ALTER TABLE chunks DROP COLUMN IF EXISTS source_version;

ALTER TABLE index_runs DROP COLUMN IF EXISTS chunker_version;
