"""
backend/connectors/postgres/privilege.py — Strict privilege inspection and refusal.

Enforces least-privilege principles:
- Rejects roles with superuser, createrole, createdb, replication, or bypassrls.
- Rejects roles with write privileges (INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES, TRIGGER)
  on any user table in the database.
- Provides a clean remediation snippet for creating a ragify_reader role.
"""

from typing import List, Optional, Tuple
import psycopg2

LEAST_PRIVILEGE_REMEDIATION_SNIPPET = """-- Create dedicated read-only role for Ragify:
CREATE ROLE ragify_reader WITH LOGIN PASSWORD '<STRONG_PASSWORD>';
GRANT USAGE ON SCHEMA public TO ragify_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO ragify_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO ragify_reader;"""


class PrivilegeRefusalError(Exception):
    def __init__(self, message: str, remediation_snippet: str = LEAST_PRIVILEGE_REMEDIATION_SNIPPET):
        super().__init__(message)
        self.message = message
        self.remediation_snippet = remediation_snippet


def check_connection_privileges(conn: psycopg2.extensions.connection, target_schema: str = "public") -> Tuple[bool, Optional[str]]:
    """
    Inspects active connection user attributes and grants.
    Returns (True, None) if least-privilege checks pass.
    Raises PrivilegeRefusalError if elevated privileges or write grants are detected.
    """
    cur = conn.cursor()

    # 1. Check administrative & bypass flags in pg_roles
    cur.execute("""
        SELECT rolname, rolsuper, rolcreaterole, rolcreatedb, rolreplication, rolbypassrls
        FROM pg_roles
        WHERE rolname = current_user;
    """)
    role_info = cur.fetchone()

    if role_info:
        rolname, superuser, createrole, createdb, replication, bypassrls = role_info
        violations = []
        if superuser:
            violations.append("SUPERUSER")
        if createrole:
            violations.append("CREATEROLE")
        if createdb:
            violations.append("CREATEDB")
        if replication:
            violations.append("REPLICATION")
        if bypassrls:
            violations.append("BYPASSRLS")

        if violations:
            msg = (
                f"Connection refused: Database role '{rolname}' has administrative privileges "
                f"({', '.join(violations)}). Ragify requires a dedicated least-privilege read-only role."
            )
            raise PrivilegeRefusalError(msg)

    # 2. Check for write permissions on tables (including inherited role grants)
    cur.execute("""
        SELECT table_schema, table_name,
               CASE
                   WHEN has_table_privilege(current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'INSERT') THEN 'INSERT'
                   WHEN has_table_privilege(current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'UPDATE') THEN 'UPDATE'
                   WHEN has_table_privilege(current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'DELETE') THEN 'DELETE'
                   WHEN has_table_privilege(current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'TRUNCATE') THEN 'TRUNCATE'
                   WHEN has_table_privilege(current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'REFERENCES') THEN 'REFERENCES'
                   WHEN has_table_privilege(current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'TRIGGER') THEN 'TRIGGER'
               END AS privilege_type
        FROM information_schema.tables
        WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
          AND table_type = 'BASE TABLE'
          AND (
              has_table_privilege(current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'INSERT')
              OR has_table_privilege(current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'UPDATE')
              OR has_table_privilege(current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'DELETE')
              OR has_table_privilege(current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'TRUNCATE')
              OR has_table_privilege(current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'REFERENCES')
              OR has_table_privilege(current_user, quote_ident(table_schema) || '.' || quote_ident(table_name), 'TRIGGER')
          )
        LIMIT 10;
    """)
    write_grants = cur.fetchall()

    if write_grants:
        sample_grants = [f"{r[0]}.{r[1]} ({r[2]})" for r in write_grants[:3]]
        msg = (
            f"Connection refused: Database user has write privileges on target tables "
            f"(e.g. {', '.join(sample_grants)}). Ragify requires strict read-only access."
        )
        raise PrivilegeRefusalError(msg)

    cur.close()
    return True, None
