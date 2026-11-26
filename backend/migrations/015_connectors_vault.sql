-- 015_connectors_vault.sql: Credentials Vault & Connector Framework
-- Idempotent migration for Locus Stage A

-- 1. Tenant Keys (Envelope Encryption Data Keys)
CREATE TABLE IF NOT EXISTS tenant_keys (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    encrypted_data_key BYTEA NOT NULL,
    data_key_nonce BYTEA NOT NULL,
    master_key_id TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_tenant_keys_tenant_master ON tenant_keys(tenant_id, master_key_id);
CREATE INDEX IF NOT EXISTS idx_tenant_keys_tenant ON tenant_keys(tenant_id);

-- 2. Connectors
CREATE TABLE IF NOT EXISTS connectors (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    type TEXT NOT NULL,
    name TEXT NOT NULL,
    space_id INTEGER REFERENCES spaces(id) ON DELETE SET NULL,
    config JSONB NOT NULL DEFAULT '{}'::jsonb,
    secret_ciphertext BYTEA NOT NULL,
    secret_nonce BYTEA NOT NULL,
    key_id TEXT NOT NULL,
    secret_fingerprint TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    schedule TEXT NOT NULL DEFAULT 'manual',
    last_sync_at TIMESTAMP WITH TIME ZONE NULL,
    created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_connectors_tenant ON connectors(tenant_id);
CREATE INDEX IF NOT EXISTS idx_connectors_space ON connectors(space_id);
CREATE INDEX IF NOT EXISTS idx_connectors_type ON connectors(type);

-- 3. Sync Runs
CREATE TABLE IF NOT EXISTS sync_runs (
    id SERIAL PRIMARY KEY,
    connector_id INTEGER NOT NULL REFERENCES connectors(id) ON DELETE CASCADE,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    started_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    finished_at TIMESTAMP WITH TIME ZONE NULL,
    status TEXT NOT NULL,
    stats JSONB NOT NULL DEFAULT '{"added": 0, "changed": 0, "removed": 0, "unchanged": 0}'::jsonb,
    error TEXT NULL,
    source_version_ids JSONB NOT NULL DEFAULT '[]'::jsonb
);
CREATE INDEX IF NOT EXISTS idx_sync_runs_connector ON sync_runs(connector_id);
CREATE INDEX IF NOT EXISTS idx_sync_runs_tenant ON sync_runs(tenant_id);
CREATE INDEX IF NOT EXISTS idx_sync_runs_status ON sync_runs(status);

-- 4. Connector Audit
CREATE TABLE IF NOT EXISTS connector_audit (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    connector_id INTEGER REFERENCES connectors(id) ON DELETE CASCADE,
    event TEXT NOT NULL,
    actor_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    ts TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_connector_audit_tenant ON connector_audit(tenant_id);
CREATE INDEX IF NOT EXISTS idx_connector_audit_connector ON connector_audit(connector_id);

-- 5. Enable and Force Row Level Security (RLS)
ALTER TABLE tenant_keys ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_keys FORCE ROW LEVEL SECURITY;

ALTER TABLE connectors ENABLE ROW LEVEL SECURITY;
ALTER TABLE connectors FORCE ROW LEVEL SECURITY;

ALTER TABLE sync_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE sync_runs FORCE ROW LEVEL SECURITY;

ALTER TABLE connector_audit ENABLE ROW LEVEL SECURITY;
ALTER TABLE connector_audit FORCE ROW LEVEL SECURITY;

-- 6. Tenant isolation policies
DROP POLICY IF EXISTS tenant_isolation_policy ON tenant_keys;
CREATE POLICY tenant_isolation_policy ON tenant_keys
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

DROP POLICY IF EXISTS tenant_isolation_policy ON connectors;
CREATE POLICY tenant_isolation_policy ON connectors
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

DROP POLICY IF EXISTS tenant_isolation_policy ON sync_runs;
CREATE POLICY tenant_isolation_policy ON sync_runs
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

DROP POLICY IF EXISTS tenant_isolation_policy ON connector_audit;
CREATE POLICY tenant_isolation_policy ON connector_audit
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

-- 7. Grant DML permissions to locus_app
GRANT SELECT, INSERT, UPDATE, DELETE ON tenant_keys, connectors, sync_runs, connector_audit TO locus_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO locus_app;
