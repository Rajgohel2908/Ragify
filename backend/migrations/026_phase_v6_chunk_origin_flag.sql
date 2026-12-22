-- migrations/026_phase_v6_chunk_origin_flag.sql
-- Phase V6: Ingest-time chunk injection tagging & quarantine columns.

ALTER TABLE chunks ADD COLUMN IF NOT EXISTS origin_flag TEXT NOT NULL DEFAULT 'clean';
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS quarantined BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS ix_chunks_quarantined_origin_flag ON chunks (quarantined, origin_flag);
