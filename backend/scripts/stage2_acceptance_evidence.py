"""
stage2_acceptance_evidence.py - Collects raw Stage 2 acceptance outputs for Ragify RLS.
"""
import os
import sys
import urllib.parse
from pathlib import Path
import psycopg2

# Load backend/.env
_backend_dir = Path(__file__).resolve().parent.parent
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))
from env_loading import load_app_dotenv  # noqa: E402

# backend/.env, else the nearest parent .env; never under pytest (env_loading.py)
load_app_dotenv()

def main():
    dev_url = os.getenv("DATABASE_URL", "")
    parsed = urllib.parse.urlparse(dev_url)
    test_url = urllib.parse.urlunparse(parsed._replace(path="/ragstudio_test", scheme="postgresql"))
    test_url = os.environ.get("TEST_DATABASE_URL", test_url)

    # mask password in print
    masked_url = urllib.parse.urlunparse(parsed._replace(netloc=f"{parsed.username}:***@{parsed.hostname}:{parsed.port}", path="/ragstudio_test", scheme="postgresql"))
    print("=" * 60)
    print("STAGE 2 ACCEPTANCE EVIDENCE: MULTI-TENANCY & ROW LEVEL SECURITY")
    print(f"Target Database: {masked_url}")
    print("=" * 60)

    conn = psycopg2.connect(test_url)
    cur = conn.cursor()

    print("\n--- 1. RLS STATUS & POLICIES ON TENANT TABLES (psql \\d equivalent) ---")
    cur.execute("""
        SELECT 
            c.relname AS table_name,
            c.relrowsecurity AS rls_enabled,
            c.relforcerowsecurity AS rls_forced,
            p.polname AS policy_name,
            p.polcmd AS policy_cmd,
            p.polpermissive AS permissive,
            pg_get_expr(p.polqual, p.polrelid) AS using_expression,
            pg_get_expr(p.polwithcheck, p.polrelid) AS with_check_expression
        FROM pg_class c
        LEFT JOIN pg_policy p ON p.polrelid = c.oid
        WHERE c.relname IN ('sources', 'documents', 'files', 'chunks', 'queries')
        ORDER BY c.relname;
    """)
    rows = cur.fetchall()
    for r in rows:
        print(f"Table: {r[0]}")
        print(f"  RLS Enabled: {r[1]} | FORCE RLS: {r[2]}")
        print(f"  Policy Name: {r[3]} (Command: {r[4]}, Permissive: {r[5]})")
        print(f"  USING:       {r[6]}")
        print(f"  WITH CHECK:  {r[7]}\n")

    print("\n--- 2. ROW COUNT VERIFICATION UNDER BOTH TENANTS ---")
    # Query available tenant
    cur.execute("SELECT id FROM tenants LIMIT 1;")
    tenant_row = cur.fetchone()
    if not tenant_row:
        cur.execute("INSERT INTO tenants (name, slug, plan, status, limits, created_at) VALUES ('Demo Org', 'demo-org', 'free', 'active', '{}', NOW()) RETURNING id;")
        t1_id = cur.fetchone()[0]
        conn.commit()
    else:
        t1_id = tenant_row[0]

    # Switch to locus_app role so superuser bypass does not ignore RLS
    cur.execute("SET ROLE locus_app;")

    cur.execute(f"SET locus.tenant_id = '{t1_id}';")
    cur.execute(f"INSERT INTO sources (tenant_id, name, source_type) VALUES ({t1_id}, 'tenant_1_source', 'web') ON CONFLICT DO NOTHING;")
    conn.commit()

    # Query under Tenant 1
    cur.execute("SET ROLE locus_app;")
    cur.execute(f"SET locus.tenant_id = '{t1_id}';")
    cur.execute("SELECT COUNT(*) FROM sources;")
    t1_sources = cur.fetchone()[0]

    # Query under Tenant 2 (isolated tenant ID 999999)
    cur.execute("SET ROLE locus_app;")
    cur.execute("SET locus.tenant_id = '999999';")
    cur.execute("SELECT COUNT(*) FROM sources;")
    t2_sources = cur.fetchone()[0]

    print(f"Tenant 1 (id={t1_id}) sources count:      {t1_sources}")
    print(f"Tenant 2 (id=999999) sources count: {t2_sources}")
    print(f"RLS Isolation Confirmed: {t1_sources >= 1 and t2_sources == 0}")

    # Clean up test source
    cur.execute("SET ROLE locus_app;")
    cur.execute(f"SET locus.tenant_id = '{t1_id}';")
    cur.execute("DELETE FROM sources WHERE name = 'tenant_1_source';")
    conn.commit()

    cur.close()
    conn.close()

if __name__ == "__main__":
    main()
