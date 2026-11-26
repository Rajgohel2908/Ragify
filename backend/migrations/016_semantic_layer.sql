-- 016_semantic_layer.sql: Semantic Layer & Data Access Controls
-- Idempotent migration for Locus Stages C & D

-- 1. Semantic Tables
CREATE TABLE IF NOT EXISTS semantic_tables (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    source_id INTEGER REFERENCES sources(id) ON DELETE CASCADE,
    table_name TEXT NOT NULL,
    access_class TEXT NOT NULL DEFAULT 'private' CHECK (access_class IN ('public', 'user_scoped', 'private')),
    owner_key_column TEXT NULL,
    description TEXT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_semantic_tables_tenant_name ON semantic_tables(tenant_id, table_name);
CREATE INDEX IF NOT EXISTS idx_semantic_tables_tenant ON semantic_tables(tenant_id);
CREATE INDEX IF NOT EXISTS idx_semantic_tables_source ON semantic_tables(source_id);
CREATE INDEX IF NOT EXISTS idx_semantic_tables_access ON semantic_tables(access_class);

-- 2. Semantic Columns
CREATE TABLE IF NOT EXISTS semantic_columns (
    id SERIAL PRIMARY KEY,
    table_id INTEGER NOT NULL REFERENCES semantic_tables(id) ON DELETE CASCADE,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    column_name TEXT NOT NULL,
    data_type TEXT NOT NULL,
    description TEXT NULL,
    synonyms TEXT[] NOT NULL DEFAULT '{}',
    is_dimension BOOLEAN NOT NULL DEFAULT FALSE,
    is_measure BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_semantic_columns_table_col ON semantic_columns(table_id, column_name);
CREATE INDEX IF NOT EXISTS idx_semantic_columns_table ON semantic_columns(table_id);
CREATE INDEX IF NOT EXISTS idx_semantic_columns_tenant ON semantic_columns(tenant_id);

-- 3. Metrics
CREATE TABLE IF NOT EXISTS metrics (
    id SERIAL PRIMARY KEY,
    tenant_id INTEGER NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT NULL,
    formula TEXT NOT NULL,
    table_id INTEGER REFERENCES semantic_tables(id) ON DELETE CASCADE,
    access_class TEXT NOT NULL DEFAULT 'private' CHECK (access_class IN ('public', 'user_scoped', 'private')),
    filters JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_metrics_tenant_name ON metrics(tenant_id, name);
CREATE INDEX IF NOT EXISTS idx_metrics_tenant ON metrics(tenant_id);
CREATE INDEX IF NOT EXISTS idx_metrics_table ON metrics(table_id);
CREATE INDEX IF NOT EXISTS idx_metrics_access ON metrics(access_class);

-- 4. User Token Configuration on Assistants
ALTER TABLE assistants
    ADD COLUMN IF NOT EXISTS user_token_config JSONB NOT NULL DEFAULT '{}'::jsonb;

-- 5. Enable and Force Row Level Security (RLS)
ALTER TABLE semantic_tables ENABLE ROW LEVEL SECURITY;
ALTER TABLE semantic_tables FORCE ROW LEVEL SECURITY;

ALTER TABLE semantic_columns ENABLE ROW LEVEL SECURITY;
ALTER TABLE semantic_columns FORCE ROW LEVEL SECURITY;

ALTER TABLE metrics ENABLE ROW LEVEL SECURITY;
ALTER TABLE metrics FORCE ROW LEVEL SECURITY;

-- 6. Tenant Isolation Policies
DROP POLICY IF EXISTS tenant_isolation_policy ON semantic_tables;
CREATE POLICY tenant_isolation_policy ON semantic_tables
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

DROP POLICY IF EXISTS tenant_isolation_policy ON semantic_columns;
CREATE POLICY tenant_isolation_policy ON semantic_columns
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

DROP POLICY IF EXISTS tenant_isolation_policy ON metrics;
CREATE POLICY tenant_isolation_policy ON metrics
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::integer);

-- 7. Grant DML Permissions to locus_app
GRANT SELECT, INSERT, UPDATE, DELETE ON semantic_tables, semantic_columns, metrics TO locus_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO locus_app;
