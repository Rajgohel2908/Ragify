-- migrations/020_shared_chats.sql
-- Public shareable snapshot links for workspace chat threads.

CREATE TABLE IF NOT EXISTS shared_chats (
    id SERIAL PRIMARY KEY,
    token VARCHAR(64) NOT NULL UNIQUE,
    tenant_id INT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    thread_id INT NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    snapshot_messages JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_by INT NULL REFERENCES users(id) ON DELETE SET NULL,
    revoked_at TIMESTAMP WITHOUT TIME ZONE NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_shared_chats_token ON shared_chats(token);
CREATE INDEX IF NOT EXISTS ix_shared_chats_thread_id ON shared_chats(thread_id);
