-- migrations/013_tenants_rls.sql
-- Stage 2: Multi-Tenancy and Row-Level Security (RLS)
-- Idempotent, safe to run multiple times.

-- 1. Ensure Default Workspace tenant exists for backfilling legacy data
INSERT INTO tenants (name, slug, plan, status, limits, created_at)
VALUES ('Default Workspace', 'default-workspace', 'free', 'active', '{"max_users": 10, "max_assistants": 5, "max_spaces": 10, "max_documents": 1000}'::jsonb, NOW())
ON CONFLICT (slug) DO UPDATE SET status = 'active';

-- 2. Create database roles if they do not exist
DO $role$ BEGIN IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'locus_owner') THEN EXECUTE 'CREATE ROLE locus_owner WITH LOGIN BYPASSRLS'; END IF; IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'locus_app') THEN EXECUTE 'CREATE ROLE locus_app WITH LOGIN NOBYPASSRLS'; END IF; END $role$;

GRANT USAGE ON SCHEMA public TO locus_app;
GRANT ALL ON ALL TABLES IN SCHEMA public TO locus_app;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO locus_app;

-- 3. Add tenant_id NOT NULL, indexes, and RLS policies on all tenant-owned tables

-- files
ALTER TABLE files ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE files SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE files ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_files_tenant_id ON files(tenant_id, id);
ALTER TABLE files ENABLE ROW LEVEL SECURITY;
ALTER TABLE files FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON files;
CREATE POLICY tenant_isolation_policy ON files FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- quality_reports
ALTER TABLE quality_reports ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE quality_reports SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE quality_reports ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_quality_reports_tenant_id ON quality_reports(tenant_id, id);
ALTER TABLE quality_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE quality_reports FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON quality_reports;
CREATE POLICY tenant_isolation_policy ON quality_reports FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- sources
ALTER TABLE sources ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE sources SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE sources ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_sources_tenant_id ON sources(tenant_id, id);
ALTER TABLE sources ENABLE ROW LEVEL SECURITY;
ALTER TABLE sources FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON sources;
CREATE POLICY tenant_isolation_policy ON sources FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- documents
ALTER TABLE documents ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE documents d SET tenant_id = s.tenant_id FROM sources s WHERE d.source_id = s.id AND d.tenant_id IS NULL;
UPDATE documents SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE documents ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_documents_tenant_id ON documents(tenant_id, id);
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON documents;
CREATE POLICY tenant_isolation_policy ON documents FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- records
ALTER TABLE records ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE records r SET tenant_id = s.tenant_id FROM sources s WHERE r.source_id = s.id AND r.tenant_id IS NULL;
UPDATE records SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE records ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_records_tenant_id ON records(tenant_id, id);
ALTER TABLE records ENABLE ROW LEVEL SECURITY;
ALTER TABLE records FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON records;
CREATE POLICY tenant_isolation_policy ON records FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- source_versions
ALTER TABLE source_versions ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE source_versions sv SET tenant_id = s.tenant_id FROM sources s WHERE sv.source_id = s.id AND sv.tenant_id IS NULL;
UPDATE source_versions SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE source_versions ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_source_versions_tenant_id ON source_versions(tenant_id, id);
ALTER TABLE source_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE source_versions FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON source_versions;
CREATE POLICY tenant_isolation_policy ON source_versions FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- column_roles
ALTER TABLE column_roles ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE column_roles cr SET tenant_id = s.tenant_id FROM sources s WHERE cr.source_id = s.id AND cr.tenant_id IS NULL;
UPDATE column_roles SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE column_roles ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_column_roles_tenant_id ON column_roles(tenant_id, id);
ALTER TABLE column_roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE column_roles FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON column_roles;
CREATE POLICY tenant_isolation_policy ON column_roles FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- cleaning_proposals
ALTER TABLE cleaning_proposals ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE cleaning_proposals cp SET tenant_id = s.tenant_id FROM sources s WHERE cp.source_id = s.id AND cp.tenant_id IS NULL;
UPDATE cleaning_proposals SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE cleaning_proposals ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_cleaning_proposals_tenant_id ON cleaning_proposals(tenant_id, id);
ALTER TABLE cleaning_proposals ENABLE ROW LEVEL SECURITY;
ALTER TABLE cleaning_proposals FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON cleaning_proposals;
CREATE POLICY tenant_isolation_policy ON cleaning_proposals FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- transform_log
ALTER TABLE transform_log ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE transform_log tl SET tenant_id = cp.tenant_id FROM cleaning_proposals cp WHERE tl.proposal_id = cp.id AND tl.tenant_id IS NULL;
UPDATE transform_log SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE transform_log ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_transform_log_tenant_id ON transform_log(tenant_id, id);
ALTER TABLE transform_log ENABLE ROW LEVEL SECURITY;
ALTER TABLE transform_log FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON transform_log;
CREATE POLICY tenant_isolation_policy ON transform_log FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- index_runs
ALTER TABLE index_runs ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE index_runs ir SET tenant_id = s.tenant_id FROM sources s WHERE ir.source_id = s.id AND ir.tenant_id IS NULL;
UPDATE index_runs SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE index_runs ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_index_runs_tenant_id ON index_runs(tenant_id, id);
ALTER TABLE index_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE index_runs FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON index_runs;
CREATE POLICY tenant_isolation_policy ON index_runs FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- chunks
ALTER TABLE chunks ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE chunks c SET tenant_id = ir.tenant_id FROM index_runs ir WHERE c.index_run_id = ir.id AND c.tenant_id IS NULL;
UPDATE chunks SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE chunks ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_chunks_tenant_id ON chunks(tenant_id, id);
ALTER TABLE chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON chunks;
CREATE POLICY tenant_isolation_policy ON chunks FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- queries
ALTER TABLE queries ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE queries SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE queries ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_queries_tenant_id ON queries(tenant_id, id);
ALTER TABLE queries ENABLE ROW LEVEL SECURITY;
ALTER TABLE queries FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON queries;
CREATE POLICY tenant_isolation_policy ON queries FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- retrieval_results
ALTER TABLE retrieval_results ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE retrieval_results rr SET tenant_id = q.tenant_id FROM queries q WHERE rr.query_id = q.id AND rr.tenant_id IS NULL;
UPDATE retrieval_results SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE retrieval_results ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_retrieval_results_tenant_id ON retrieval_results(tenant_id, id);
ALTER TABLE retrieval_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE retrieval_results FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON retrieval_results;
CREATE POLICY tenant_isolation_policy ON retrieval_results FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- document_overrides
ALTER TABLE document_overrides ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE document_overrides do_tab SET tenant_id = d.tenant_id FROM documents d WHERE do_tab.document_id = d.id AND do_tab.tenant_id IS NULL;
UPDATE document_overrides SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE document_overrides ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_document_overrides_tenant_id ON document_overrides(tenant_id, id);
ALTER TABLE document_overrides ENABLE ROW LEVEL SECURITY;
ALTER TABLE document_overrides FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON document_overrides;
CREATE POLICY tenant_isolation_policy ON document_overrides FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- recommendations
ALTER TABLE recommendations ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE recommendations SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE recommendations ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_recommendations_tenant_id ON recommendations(tenant_id, id);
ALTER TABLE recommendations ENABLE ROW LEVEL SECURITY;
ALTER TABLE recommendations FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON recommendations;
CREATE POLICY tenant_isolation_policy ON recommendations FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- pipeline_configs
ALTER TABLE pipeline_configs ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE pipeline_configs SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE pipeline_configs ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_pipeline_configs_tenant_id ON pipeline_configs(tenant_id, id);
ALTER TABLE pipeline_configs ENABLE ROW LEVEL SECURITY;
ALTER TABLE pipeline_configs FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON pipeline_configs;
CREATE POLICY tenant_isolation_policy ON pipeline_configs FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- eval_suites
ALTER TABLE eval_suites ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE eval_suites SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE eval_suites ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_eval_suites_tenant_id ON eval_suites(tenant_id, id);
ALTER TABLE eval_suites ENABLE ROW LEVEL SECURITY;
ALTER TABLE eval_suites FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON eval_suites;
CREATE POLICY tenant_isolation_policy ON eval_suites FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- eval_items
ALTER TABLE eval_items ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE eval_items ei SET tenant_id = es.tenant_id FROM eval_suites es WHERE ei.suite_id = es.id AND ei.tenant_id IS NULL;
UPDATE eval_items SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE eval_items ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_eval_items_tenant_id ON eval_items(tenant_id, id);
ALTER TABLE eval_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE eval_items FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON eval_items;
CREATE POLICY tenant_isolation_policy ON eval_items FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- eval_runs
ALTER TABLE eval_runs ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE eval_runs er SET tenant_id = es.tenant_id FROM eval_suites es WHERE er.suite_id = es.id AND er.tenant_id IS NULL;
UPDATE eval_runs SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE eval_runs ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_eval_runs_tenant_id ON eval_runs(tenant_id, id);
ALTER TABLE eval_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE eval_runs FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON eval_runs;
CREATE POLICY tenant_isolation_policy ON eval_runs FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- eval_results
ALTER TABLE eval_results ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE eval_results er SET tenant_id = run.tenant_id FROM eval_runs run WHERE er.run_id = run.id AND er.tenant_id IS NULL;
UPDATE eval_results SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE eval_results ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_eval_results_tenant_id ON eval_results(tenant_id, id);
ALTER TABLE eval_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE eval_results FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON eval_results;
CREATE POLICY tenant_isolation_policy ON eval_results FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- doctor_reports
ALTER TABLE doctor_reports ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE doctor_reports SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE doctor_reports ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_doctor_reports_tenant_id ON doctor_reports(tenant_id, id);
ALTER TABLE doctor_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE doctor_reports FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON doctor_reports;
CREATE POLICY tenant_isolation_policy ON doctor_reports FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);

-- doctor_findings
ALTER TABLE doctor_findings ADD COLUMN IF NOT EXISTS tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE;
UPDATE doctor_findings df SET tenant_id = dr.tenant_id FROM doctor_reports dr WHERE df.report_id = dr.id AND df.tenant_id IS NULL;
UPDATE doctor_findings SET tenant_id = (SELECT id FROM tenants WHERE slug = 'default-workspace') WHERE tenant_id IS NULL;
ALTER TABLE doctor_findings ALTER COLUMN tenant_id SET NOT NULL;
CREATE INDEX IF NOT EXISTS ix_doctor_findings_tenant_id ON doctor_findings(tenant_id, id);
ALTER TABLE doctor_findings ENABLE ROW LEVEL SECURITY;
ALTER TABLE doctor_findings FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS tenant_isolation_policy ON doctor_findings;
CREATE POLICY tenant_isolation_policy ON doctor_findings FOR ALL USING (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int) WITH CHECK (tenant_id = NULLIF(current_setting('locus.tenant_id', true), '')::int);
