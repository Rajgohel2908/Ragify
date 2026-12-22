-- Migration 027: Assistants workspace chat binding, BYO LLM settings & user preferences
ALTER TABLE tenants ADD COLUMN IF NOT EXISTS settings JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE users ADD COLUMN IF NOT EXISTS preferences JSONB NOT NULL DEFAULT '{}'::jsonb;

ALTER TABLE assistants ADD COLUMN IF NOT EXISTS starter_prompts JSONB NOT NULL DEFAULT '[]'::jsonb;
ALTER TABLE assistants ADD COLUMN IF NOT EXISTS allow_diagrams BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE assistants ADD COLUMN IF NOT EXISTS strict_citations BOOLEAN NOT NULL DEFAULT TRUE;

ALTER TABLE chat_threads ADD COLUMN IF NOT EXISTS assistant_id INTEGER NULL REFERENCES assistants(id) ON DELETE SET NULL;
ALTER TABLE chat_threads ADD COLUMN IF NOT EXISTS llm_override JSONB NULL;
CREATE INDEX IF NOT EXISTS ix_chat_threads_assistant_id ON chat_threads(assistant_id);
