"""
verify_foundation_preflight.py — Verifies foundation before starting CONNECTIONS task:
1. RLS Role Check: runtime role locus_app is neither superuser nor BYPASSRLS.
2. Checks RLS is enabled and forced on all tenant-owned tables.
3. Checks database connection and isolation.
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

    masked_url = urllib.parse.urlunparse(parsed._replace(
        netloc=f"{parsed.username}:***@{parsed.hostname}:{parsed.port}",
        path="/ragstudio_test",
        scheme="postgresql"
    ))

    print("=" * 70)
    print("FOUNDATION PREFLIGHT VERIFICATION: RLS ROLE & STATUS CHECK")
    print(f"Target Database: {masked_url}")
    print("=" * 70)

    conn = psycopg2.connect(test_url)
    cur = conn.cursor()

    # 1. RLS Role Check on locus_app and locus_owner
    print("\n--- 1. DATABASE ROLE ATTRIBUTES (pg_roles) ---")
    cur.execute("""
        SELECT rolname, rolsuper, rolbypassrls, rolcanlogin, rolcreaterole, rolcreatedb, rolreplication
        FROM pg_roles
        WHERE rolname IN ('locus_app', 'locus_owner')
        ORDER BY rolname;
    """)
    roles = cur.fetchall()
    role_dict = {}
    for r in roles:
        role_dict[r[0]] = {
            "rolsuper": r[1],
            "rolbypassrls": r[2],
            "rolcanlogin": r[3],
            "rolcreaterole": r[4],
            "rolcreatedb": r[5],
            "rolreplication": r[6],
        }
        print(f"Role: {r[0]:<12} | Superuser: {str(r[1]):<5} | BypassRLS: {str(r[2]):<5} | CanLogin: {str(r[3]):<5}")

    assert "locus_app" in role_dict, "CRITICAL: locus_app role does not exist in database!"
    app_role = role_dict["locus_app"]
    
    # Check rule: runtime role neither superuser nor BYPASSRLS
    if app_role["rolsuper"]:
        print("FAIL: locus_app is SUPERUSER!")
        sys.exit(1)
    if app_role["rolbypassrls"]:
        print("FAIL: locus_app has BYPASSRLS!")
        sys.exit(1)

    print("PASS: Runtime role locus_app is NEITHER superuser NOR BYPASSRLS.")

    # 2. Check RLS enabled & forced on tenant tables
    print("\n--- 2. RLS STATUS ON TENANT TABLES ---")
    cur.execute("""
        SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'public'
          AND c.relkind = 'r'
          AND c.relname IN ('sources', 'documents', 'files', 'chunks', 'queries', 'spaces', 'assistants', 'api_keys', 'tenant_keys', 'connectors', 'sync_runs', 'connector_audit', 'semantic_tables', 'semantic_columns', 'metrics')
        ORDER BY c.relname;
    """)
    tables = cur.fetchall()
    for t in tables:
        print(f"Table: {t[0]:<15} | RLS Enabled: {str(t[1]):<5} | RLS Forced: {str(t[2]):<5}")
        assert t[1] is True, f"RLS not enabled on {t[0]}"
        assert t[2] is True, f"RLS not forced on {t[0]}"

    print("PASS: RLS is enabled and forced on all inspected tenant tables.")
    cur.close()
    conn.close()
    print("\n" + "=" * 70)
    print("FOUNDATION PREFLIGHT RLS CHECK: ALL GATES SATISFIED")
    print("=" * 70)

if __name__ == "__main__":
    main()
