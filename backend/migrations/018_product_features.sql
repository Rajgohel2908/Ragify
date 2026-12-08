-- migrations/018_product_features.sql
-- End-user query feedback, semantic answer cache, and tenant webhooks with RLS.

CREATE TABLE IF NOT EXISTS query_feedback (
    id SERIAL PRIMARY KEY,
    tenant_id INT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    query_id INT NULL REFERENCES queries(id) ON DELETE SET NULL,
    assistant_id INT NULL REFERENCES assistants(id) ON DELETE SET NULL,
    rating TEXT NOT NULL,
    reason TEXT NULL,
    comment TEXT NULL,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_query_feedback_tenant_id ON query_feedback(tenant_id, id);
ALTER TABLE query_feedback ENABLE ROW LEVEL SECURITY;
ALTER TABLE query_feedback FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON query_feedback;
CREATE POLICY tenant_isolation_policy ON query_feedback FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

CREATE TABLE IF NOT EXISTS semantic_cache (
    id SERIAL PRIMARY KEY,
    tenant_id INT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    scope_key TEXT NOT NULL,
    index_version_key TEXT NOT NULL,
    question TEXT NOT NULL,
    question_embedding JSONB NOT NULL,
    answer TEXT NOT NULL,
    citations JSONB NOT NULL DEFAULT '[]'::jsonb,
    route TEXT NULL,
    answer_type TEXT NOT NULL DEFAULT 'generated',
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_semantic_cache_tenant_scope ON semantic_cache(tenant_id, scope_key, index_version_key);
ALTER TABLE semantic_cache ENABLE ROW LEVEL SECURITY;
ALTER TABLE semantic_cache FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON semantic_cache;
CREATE POLICY tenant_isolation_policy ON semantic_cache FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

CREATE TABLE IF NOT EXISTS tenant_webhooks (
    id SERIAL PRIMARY KEY,
    tenant_id INT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    events JSONB NOT NULL DEFAULT '[]'::jsonb,
    secret_hint TEXT NULL,
    enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_tenant_webhooks_tenant_id ON tenant_webhooks(tenant_id, id);
ALTER TABLE tenant_webhooks ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenant_webhooks FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON tenant_webhooks;
CREATE POLICY tenant_isolation_policy ON tenant_webhooks FOR ALL
    USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int)
    WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);
