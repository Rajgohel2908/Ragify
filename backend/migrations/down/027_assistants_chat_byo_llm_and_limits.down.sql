DROP INDEX IF EXISTS ix_chat_threads_assistant_id;
ALTER TABLE chat_threads DROP COLUMN IF EXISTS llm_override;
ALTER TABLE chat_threads DROP COLUMN IF EXISTS assistant_id;
ALTER TABLE assistants DROP COLUMN IF EXISTS strict_citations;
ALTER TABLE assistants DROP COLUMN IF EXISTS allow_diagrams;
ALTER TABLE assistants DROP COLUMN IF EXISTS starter_prompts;
ALTER TABLE users DROP COLUMN IF EXISTS preferences;
ALTER TABLE tenants DROP COLUMN IF EXISTS settings;
