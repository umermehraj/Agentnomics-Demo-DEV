-- Migration 005: Add Extension Registry and Data Sources System
-- Enables pluggable data source extensions (CSV, SAP, Database, etc.)

-- Table 1: extension_registry
-- Catalog of available extension types (what CAN be used)
CREATE TABLE IF NOT EXISTS extension_registry (
    id SERIAL PRIMARY KEY,
    uuid UUID UNIQUE NOT NULL DEFAULT gen_random_uuid(),
    extension_type VARCHAR(50) UNIQUE NOT NULL,
    display_name VARCHAR(255) NOT NULL,
    icon VARCHAR(100),
    description TEXT,
    config_schema JSONB NOT NULL,
    python_class_path VARCHAR(500) NOT NULL,
    is_enabled BOOLEAN DEFAULT TRUE,
    version VARCHAR(50) DEFAULT '1.0',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_extension_registry_type ON extension_registry(extension_type);
CREATE INDEX idx_extension_registry_enabled ON extension_registry(is_enabled);

-- Table 2: data_sources
-- Concrete instances of extensions (what IS actually used)
CREATE TABLE IF NOT EXISTS data_sources (
    id SERIAL PRIMARY KEY,
    uuid UUID UNIQUE NOT NULL DEFAULT gen_random_uuid(),
    extension_type VARCHAR(50) NOT NULL REFERENCES extension_registry(extension_type),
    display_name VARCHAR(255) NOT NULL,
    config JSONB NOT NULL,
    status VARCHAR(50) DEFAULT 'active',
    status_message TEXT,
    last_synced_at TIMESTAMP,
    next_sync_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_data_sources_extension_type ON data_sources(extension_type);
CREATE INDEX idx_data_sources_status ON data_sources(status);
CREATE INDEX idx_data_sources_created_at ON data_sources(created_at DESC);

-- Update reports table to reference data_sources
-- (schema_ddl and data_source_id columns should already exist from Phase 0)
ALTER TABLE reports ADD COLUMN IF NOT EXISTS data_source_id INTEGER REFERENCES data_sources(id);
CREATE INDEX IF NOT EXISTS idx_reports_data_source_id ON reports(data_source_id);
