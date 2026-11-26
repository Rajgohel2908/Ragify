-- migrations/012_auth.sql
-- Stage 1: Authentication and Accounts
-- Safe to run multiple times (idempotent with IF NOT EXISTS)

-- 1. tenants
CREATE TABLE IF NOT EXISTS tenants (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    plan TEXT NOT NULL DEFAULT 'free',
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'suspended', 'disabled')),
    limits JSONB NOT NULL DEFAULT '{"max_users": 10, "max_assistants": 5, "max_spaces": 10, "max_documents": 1000}',
    support_access_until TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

-- 2. users
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    email TEXT NOT NULL,
    email_verified_at TIMESTAMP NULL,
    password_hash TEXT NOT NULL,
    display_name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'disabled')),
    is_platform_admin BOOLEAN NOT NULL DEFAULT FALSE,
    failed_login_count INT NOT NULL DEFAULT 0,
    locked_until TIMESTAMP NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    last_login_at TIMESTAMP NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS ix_users_lower_email ON users(lower(email));

-- 3. memberships
CREATE TABLE IF NOT EXISTS memberships (
    id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tenant_id INT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('owner', 'admin', 'member', 'viewer')),
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_memberships_user_tenant UNIQUE (user_id, tenant_id)
);

CREATE INDEX IF NOT EXISTS ix_memberships_user_id ON memberships(user_id);
CREATE INDEX IF NOT EXISTS ix_memberships_tenant_id ON memberships(tenant_id);

-- 4. sessions
CREATE TABLE IF NOT EXISTS sessions (
    id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL UNIQUE,
    csrf_token_hash TEXT NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW(),
    last_seen_at TIMESTAMP NOT NULL DEFAULT NOW(),
    idle_expires_at TIMESTAMP NOT NULL,
    expires_at TIMESTAMP NOT NULL,
    ip TEXT NULL,
    user_agent TEXT NULL,
    revoked_at TIMESTAMP NULL
);

CREATE INDEX IF NOT EXISTS ix_sessions_token_hash ON sessions(token_hash);
CREATE INDEX IF NOT EXISTS ix_sessions_user_id ON sessions(user_id);

-- 5. email_tokens
CREATE TABLE IF NOT EXISTS email_tokens (
    id SERIAL PRIMARY KEY,
    user_id INT NULL REFERENCES users(id) ON DELETE CASCADE,
    tenant_id INT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    purpose TEXT NOT NULL CHECK (purpose IN ('verify_email', 'reset_password', 'invite')),
    email TEXT NOT NULL,
    role TEXT NULL CHECK (role IS NULL OR role IN ('owner', 'admin', 'member', 'viewer')),
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TIMESTAMP NOT NULL,
    used_at TIMESTAMP NULL,
    created_by INT NULL REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_email_tokens_token_hash ON email_tokens(token_hash);

-- 6. mfa_totp
CREATE TABLE IF NOT EXISTS mfa_totp (
    user_id INT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    secret_ciphertext TEXT NOT NULL,
    confirmed_at TIMESTAMP NULL,
    recovery_code_hashes JSONB NOT NULL DEFAULT '[]',
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

-- 7. auth_events
CREATE TABLE IF NOT EXISTS auth_events (
    id SERIAL PRIMARY KEY,
    ts TIMESTAMP NOT NULL DEFAULT NOW(),
    tenant_id INT NULL REFERENCES tenants(id) ON DELETE SET NULL,
    user_id INT NULL REFERENCES users(id) ON DELETE SET NULL,
    event TEXT NOT NULL,
    ip TEXT NULL,
    user_agent TEXT NULL,
    details JSONB NOT NULL DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS ix_auth_events_user_id ON auth_events(user_id);
CREATE INDEX IF NOT EXISTS ix_auth_events_tenant_id ON auth_events(tenant_id);
CREATE INDEX IF NOT EXISTS ix_auth_events_ts ON auth_events(ts);
