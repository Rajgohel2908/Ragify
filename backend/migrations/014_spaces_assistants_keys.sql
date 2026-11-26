-- 014_spaces_assistants_keys.sql: Spaces, Assistants, API Keys, and Public Chat API
-- Idempotent migration for Locus Stage 3

-- 1. Spaces
CREATE TABLE IF NOT EXISTS spaces (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    description TEXT,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_spaces_tenant_slug ON spaces(tenant_id, slug);
CREATE INDEX IF NOT EXISTS idx_spaces_tenant_slug ON spaces(tenant_id, slug);

-- 2. Space Sources Mapping
CREATE TABLE IF NOT EXISTS space_sources (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    space_id INTEGER NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_space_sources_space_source ON space_sources(space_id, source_id);
CREATE INDEX IF NOT EXISTS idx_space_sources_space ON space_sources(space_id);
CREATE INDEX IF NOT EXISTS idx_space_sources_source ON space_sources(source_id);

-- 3. Assistants
CREATE TABLE IF NOT EXISTS assistants (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    slug TEXT NOT NULL,
    description TEXT,
    system_prompt TEXT,
    model TEXT NOT NULL DEFAULT 'gemini-3.5-flash-lite',
    retrieval_k INTEGER NOT NULL DEFAULT 5,
    min_score REAL NOT NULL DEFAULT 0.3,
    strategy TEXT NOT NULL DEFAULT 'hybrid',
    answer_type TEXT NOT NULL DEFAULT 'grounded',
    is_public BOOLEAN NOT NULL DEFAULT FALSE,
    allowed_origins TEXT[] NOT NULL DEFAULT '{}',
    rate_limit_rpm INTEGER NOT NULL DEFAULT 60,
    rate_limit_rpd INTEGER NOT NULL DEFAULT 1000,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_assistants_tenant_slug ON assistants(tenant_id, slug);
CREATE INDEX IF NOT EXISTS idx_assistants_tenant_slug ON assistants(tenant_id, slug);

-- 4. Assistant Spaces Mapping
CREATE TABLE IF NOT EXISTS assistant_spaces (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    assistant_id INTEGER NOT NULL REFERENCES assistants(id) ON DELETE CASCADE,
    space_id INTEGER NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_assistant_spaces_pair ON assistant_spaces(assistant_id, space_id);
CREATE INDEX IF NOT EXISTS idx_assistant_spaces_assistant ON assistant_spaces(assistant_id);

-- 5. API Keys
CREATE TABLE IF NOT EXISTS api_keys (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    key_hash VARCHAR(64) NOT NULL UNIQUE,
    key_prefix VARCHAR(16) NOT NULL,
    name TEXT NOT NULL,
    kind VARCHAR(4) NOT NULL,
    allowed_origins TEXT[] NOT NULL DEFAULT '{}',
    rate_limit_rpm INTEGER NOT NULL DEFAULT 60,
    expires_at TIMESTAMP WITH TIME ZONE,
    revoked_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    last_used_at TIMESTAMP WITH TIME ZONE
);
CREATE INDEX IF NOT EXISTS idx_api_keys_tenant_hash ON api_keys(tenant_id, key_hash);

-- 6. Chat Sessions (for publishable client-side tokens)
CREATE TABLE IF NOT EXISTS chat_sessions (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    api_key_id INTEGER REFERENCES api_keys(id) ON DELETE CASCADE,
    token_hash VARCHAR(64) NOT NULL UNIQUE,
    origin TEXT,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_chat_sessions_hash ON chat_sessions(token_hash);

-- 7. Rate Limit Events (for atomic postgres sliding-window rate limiting)
CREATE TABLE IF NOT EXISTS rate_limit_events (
    id SERIAL PRIMARY KEY,
    bucket_key VARCHAR(128) NOT NULL,
    window_minute TIMESTAMP WITH TIME ZONE NOT NULL,
    request_count INTEGER NOT NULL DEFAULT 1
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_bucket_minute ON rate_limit_events(bucket_key, window_minute);
CREATE INDEX IF NOT EXISTS idx_rate_limit_events_bucket_window ON rate_limit_events(bucket_key, window_minute);

-- 8. Alter queries to track spaces, assistants, and API keys
ALTER TABLE queries ADD COLUMN IF NOT EXISTS space_id INTEGER REFERENCES spaces(id) ON DELETE SET NULL;
ALTER TABLE queries ADD COLUMN IF NOT EXISTS assistant_id INTEGER REFERENCES assistants(id) ON DELETE SET NULL;
ALTER TABLE queries ADD COLUMN IF NOT EXISTS api_key_id INTEGER REFERENCES api_keys(id) ON DELETE SET NULL;
ALTER TABLE source_versions ALTER COLUMN tenant_id SET DEFAULT 1;

-- 9. Seed Default Space for existing tenants and map sources
INSERT INTO spaces (tenant_id, name, slug, description, created_at)
SELECT id, 'Default Space', 'default', 'Default knowledge space', NOW()
FROM tenants
ON CONFLICT DO NOTHING;

INSERT INTO space_sources (tenant_id, space_id, source_id, created_at)
SELECT s.tenant_id, sp.id, s.id, NOW()
FROM sources s
JOIN spaces sp ON sp.tenant_id = s.tenant_id AND sp.slug = 'default'
ON CONFLICT DO NOTHING;

-- 10. Enable and force Row Level Security
ALTER TABLE spaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE spaces FORCE ROW LEVEL SECURITY;

ALTER TABLE space_sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE space_sources FORCE ROW LEVEL SECURITY;

ALTER TABLE assistants ENABLE ROW LEVEL SECURITY;
ALTER TABLE assistants FORCE ROW LEVEL SECURITY;

ALTER TABLE assistant_spaces ENABLE ROW LEVEL SECURITY;
ALTER TABLE assistant_spaces FORCE ROW LEVEL SECURITY;

ALTER TABLE api_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE api_keys FORCE ROW LEVEL SECURITY;

ALTER TABLE chat_sessions ENABLE ROW LEVEL SECURITY;
ALTER TABLE chat_sessions FORCE ROW LEVEL SECURITY;

-- 11. Tenant isolation policies
DROP POLICY IF EXISTS tenant_isolation_policy ON spaces;
CREATE POLICY tenant_isolation_policy ON spaces
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

DROP POLICY IF EXISTS tenant_isolation_policy ON space_sources;
CREATE POLICY tenant_isolation_policy ON space_sources
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

DROP POLICY IF EXISTS tenant_isolation_policy ON assistants;
CREATE POLICY tenant_isolation_policy ON assistants
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

DROP POLICY IF EXISTS tenant_isolation_policy ON assistant_spaces;
CREATE POLICY tenant_isolation_policy ON assistant_spaces
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

DROP POLICY IF EXISTS tenant_isolation_policy ON api_keys;
CREATE POLICY tenant_isolation_policy ON api_keys
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

DROP POLICY IF EXISTS tenant_isolation_policy ON chat_sessions;
CREATE POLICY tenant_isolation_policy ON chat_sessions
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

-- 12. Permissions for locus_app
GRANT SELECT, INSERT, UPDATE, DELETE ON spaces, space_sources, assistants, assistant_spaces, api_keys, chat_sessions, rate_limit_events TO locus_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO locus_app;
