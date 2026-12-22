-- migrations/down/026_phase_v6_chunk_origin_flag.down.sql
DROP INDEX IF EXISTS ix_chunks_quarantined_origin_flag;
ALTER TABLE chunks DROP COLUMN IF EXISTS quarantined;
ALTER TABLE chunks DROP COLUMN IF EXISTS origin_flag;
