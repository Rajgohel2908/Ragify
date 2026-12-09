"""
backend/scripts/make_client_db.py — Synthetic client test database and roles setup.

Creates:
- Database: client_test_db (on PostgreSQL 8887)
- Roles:
  - client_superuser: elevated SUPERUSER role (must be REFUSED by Ragify)
  - client_writer: role with write permissions (must be REFUSED by Ragify)
  - client_readonly: least-privilege role with only SELECT on 4 tables (must be ACCEPTED by Ragify)
- Tables:
  - customers (id, name, email, created_at)
  - orders (id, customer_id, amount, order_date)
  - products (id, sku, name, price)
  - staff_notes (id, customer_id, note, secret_notes, internal_token) -> secret_notes/internal_token must be excluded
- Seed initial rows for 2-sync diff testing.
"""

import os
import sys
import urllib.parse
from pathlib import Path
import psycopg2
from psycopg2.extensions import ISOLATION_LEVEL_AUTOCOMMIT

backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

_backend_dir = Path(__file__).resolve().parent.parent
if str(_backend_dir) not in sys.path:
    sys.path.insert(0, str(_backend_dir))
from env_loading import load_app_dotenv  # noqa: E402

# backend/.env, else the nearest parent .env; never under pytest (env_loading.py)
load_app_dotenv()


def get_postgres_admin_conn():
    dev_url = os.getenv("DATABASE_URL", "")
    parsed = urllib.parse.urlparse(dev_url)
    host = parsed.hostname or "localhost"
    port = parsed.port or 8887
    user = parsed.username or "postgres"
    password = parsed.password or ""

    conn = psycopg2.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        dbname="postgres",
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    return conn, host, port, user, password


def setup_client_database():
    admin_conn, host, port, user, password = get_postgres_admin_conn()
    cur = admin_conn.cursor()

    db_name = "client_test_db"
    print(f"[CLIENT_DB] Checking database '{db_name}'...")
    cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db_name,))
    if not cur.fetchone():
        cur.execute(f"CREATE DATABASE {db_name};")
        print(f"[CLIENT_DB] Created database '{db_name}'.")

    # Roles setup
    print("[CLIENT_DB] Creating / verifying roles...")
    # 1. Superuser role
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'client_superuser'")
    if not cur.fetchone():
        cur.execute("CREATE ROLE client_superuser WITH LOGIN SUPERUSER PASSWORD 'SuperSecret123!';")
        print("[CLIENT_DB] Created role 'client_superuser'.")

    # 2. Writer role
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'client_writer'")
    if not cur.fetchone():
        cur.execute("CREATE ROLE client_writer WITH LOGIN PASSWORD 'WriterPass123!';")
        print("[CLIENT_DB] Created role 'client_writer'.")

    # 3. Readonly role
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = 'client_readonly'")
    if not cur.fetchone():
        cur.execute("CREATE ROLE client_readonly WITH LOGIN PASSWORD 'ReadOnlyPass123!';")
        print("[CLIENT_DB] Created role 'client_readonly'.")

    cur.close()
    admin_conn.close()

    # Connect to client_test_db to create schema and tables
    client_conn = psycopg2.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        dbname=db_name,
    )
    client_conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    ccur = client_conn.cursor()

    print("[CLIENT_DB] Initializing tables in client_test_db...")
    ccur.execute("""
        CREATE TABLE IF NOT EXISTS customers (
            id SERIAL PRIMARY KEY,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
        );

        CREATE TABLE IF NOT EXISTS orders (
            id SERIAL PRIMARY KEY,
            customer_id INTEGER REFERENCES customers(id) ON DELETE CASCADE,
            amount NUMERIC(10, 2) NOT NULL,
            order_date DATE DEFAULT CURRENT_DATE
        );

        CREATE TABLE IF NOT EXISTS products (
            id SERIAL PRIMARY KEY,
            sku TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            price NUMERIC(10, 2) NOT NULL
        );

        CREATE TABLE IF NOT EXISTS staff_notes (
            id SERIAL PRIMARY KEY,
            customer_id INTEGER REFERENCES customers(id) ON DELETE CASCADE,
            note TEXT NOT NULL,
            secret_notes TEXT NOT NULL,
            internal_token TEXT NOT NULL
        );
    """)

    # Grant permissions
    print("[CLIENT_DB] Configuring least-privilege and writer permissions...")
    ccur.execute("""
        GRANT CONNECT ON DATABASE client_test_db TO client_readonly, client_writer;
        GRANT USAGE ON SCHEMA public TO client_readonly, client_writer;

        -- client_readonly gets ONLY SELECT
        GRANT SELECT ON customers, orders, products, staff_notes TO client_readonly;

        -- client_writer gets write privileges
        GRANT SELECT, INSERT, UPDATE, DELETE ON customers, orders, products, staff_notes TO client_writer;
    """)

    # Seed initial test records
    print("[CLIENT_DB] Seeding initial customer records...")
    ccur.execute("DELETE FROM staff_notes; DELETE FROM orders; DELETE FROM products; DELETE FROM customers;")
    ccur.execute("""
        INSERT INTO customers (id, name, email) VALUES
            (1, 'Alice Smith', 'alice@example.com'),
            (2, 'Bob Jones', 'bob@example.com'),
            (3, 'Charlie Brown', 'charlie@example.com'),
            (4, 'David Miller', 'david@example.com'),
            (5, 'Eve Adams', 'eve@example.com');
        SELECT setval('customers_id_seq', 5);

        INSERT INTO products (id, sku, name, price) VALUES
            (1, 'SKU-001', 'Widget Alpha', 29.99),
            (2, 'SKU-002', 'Widget Beta', 49.99),
            (3, 'SKU-003', 'Widget Gamma', 99.99);
        SELECT setval('products_id_seq', 3);

        INSERT INTO orders (id, customer_id, amount, order_date) VALUES
            (1, 1, 120.50, CURRENT_DATE),
            (2, 2, 75.00, CURRENT_DATE);
        SELECT setval('orders_id_seq', 2);

        INSERT INTO staff_notes (id, customer_id, note, secret_notes, internal_token) VALUES
            (1, 1, 'Standard customer account', 'High net worth VIP password: abc', 'tok_sec_111'),
            (2, 2, 'Inquired about discount', 'Credit score flagged secret', 'tok_sec_222');
        SELECT setval('staff_notes_id_seq', 2);
    """)

    ccur.close()
    client_conn.close()
    print("[CLIENT_DB READY] Synthetic client database configured successfully.")


def apply_stage2_modifications():
    """
    Apply modifications to client_test_db customers for 2nd sync diff testing:
    - 1 row added: Frank White (id=6)
    - 1 row modified: Bob Jones -> Bob Updated (id=2)
    - 1 row deleted: Eve Adams (id=5)
    - 3 rows unchanged: Alice (id=1), Charlie (id=3), David (id=4)
    Expected diff stats: {added: 1, changed: 1, removed: 1, unchanged: 3}
    """
    _, host, port, user, password = get_postgres_admin_conn()
    conn = psycopg2.connect(
        host=host,
        port=port,
        user=user,
        password=password,
        dbname="client_test_db",
    )
    conn.set_isolation_level(ISOLATION_LEVEL_AUTOCOMMIT)
    cur = conn.cursor()

    print("[CLIENT_DB MOD] Applying diff modifications to 'customers' table...")
    # 1. Add 1 row
    cur.execute("INSERT INTO customers (id, name, email) VALUES (6, 'Frank White', 'frank@example.com');")
    # 2. Modify 1 row
    cur.execute("UPDATE customers SET name = 'Bob Updated' WHERE id = 2;")
    # 3. Delete 1 row
    cur.execute("DELETE FROM customers WHERE id = 5;")

    cur.close()
    conn.close()
    print("[CLIENT_DB MOD] Modifications applied: +1 added, ~1 changed, -1 deleted.")


if __name__ == "__main__":
    setup_client_database()
