-- 028_api_key_spaces_and_persona.sql
-- Adds per-API-key Knowledge Space scoping, optional default assistant binding,
-- and client website personalization defaults.

ALTER TABLE api_keys
    ADD COLUMN IF NOT EXISTS allowed_space_ids JSONB NOT NULL DEFAULT '[]'::jsonb;

ALTER TABLE api_keys
    ADD COLUMN IF NOT EXISTS default_assistant_id INTEGER NULL REFERENCES assistants(id) ON DELETE SET NULL;

ALTER TABLE api_keys
    ADD COLUMN IF NOT EXISTS persona_config JSONB NOT NULL DEFAULT '{}'::jsonb;
