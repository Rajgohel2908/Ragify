-- migrations/019_platform_settings.sql
-- Platform-wide encrypted settings (e.g. Gemini API key & default model managed from Admin Panel).

CREATE TABLE IF NOT EXISTS platform_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW()
);
