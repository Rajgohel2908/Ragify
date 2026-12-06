-- 017_chat_threads_rls.sql — RLS isolation and grants for Workspace Chat tables

CREATE TABLE IF NOT EXISTS chat_threads (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL DEFAULT 1 REFERENCES tenants(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    title VARCHAR(255) NOT NULL DEFAULT 'New Chat',
    scope_mode VARCHAR(32) NOT NULL DEFAULT 'all',
    space_id INTEGER REFERENCES spaces(id) ON DELETE SET NULL,
    source_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id SERIAL PRIMARY KEY,
    thread_id INTEGER NOT NULL REFERENCES chat_threads(id) ON DELETE CASCADE,
    role VARCHAR(32) NOT NULL,
    content TEXT NOT NULL,
    citations JSONB NOT NULL DEFAULT '[]'::jsonb,
    status VARCHAR(32) DEFAULT 'answered',
    created_at TIMESTAMP DEFAULT NOW()
);

ALTER TABLE chat_threads ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_threads FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON chat_threads;
CREATE POLICY tenant_isolation_policy ON chat_threads
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

ALTER TABLE chat_messages ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_messages FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON chat_messages;
CREATE POLICY tenant_isolation_policy ON chat_messages
    FOR ALL
    USING (
        EXISTS (
            SELECT 1 FROM chat_threads ct
            WHERE ct.id = chat_messages.thread_id
              AND ct.tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer
        )
    )
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM chat_threads ct
            WHERE ct.id = chat_messages.thread_id
              AND ct.tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer
        )
    );

DO $$ BEGIN IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'locus_app') THEN GRANT SELECT, INSERT, UPDATE, DELETE ON chat_threads, chat_messages TO locus_app; GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO locus_app; END IF; END $$;
