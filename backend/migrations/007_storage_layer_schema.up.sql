-- Migration 007: Align schema with storage_layer branch requirements
-- Creates missing tables/constraints and aligns indexes seen in teammate schema

-- Agent role access
CREATE TABLE IF NOT EXISTS agent_role_access (
    id SERIAL PRIMARY KEY,
    agent_id INTEGER NOT NULL,
    access_tag VARCHAR(100) NOT NULL,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints
        WHERE table_name = 'agent_role_access' AND constraint_name = 'uq_agent_role_access'
    ) THEN
        ALTER TABLE agent_role_access
            ADD CONSTRAINT uq_agent_role_access UNIQUE (agent_id, access_tag);
    END IF;
END$$;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints
        WHERE table_name = 'agent_role_access' AND constraint_name = 'agent_role_access_agent_id_fkey'
    ) THEN
        ALTER TABLE agent_role_access
            ADD CONSTRAINT agent_role_access_agent_id_fkey
                FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE CASCADE;
    END IF;
END$$;
CREATE INDEX IF NOT EXISTS idx_agent_role_access_agent ON agent_role_access(agent_id);
CREATE INDEX IF NOT EXISTS idx_agent_role_access_tag ON agent_role_access(access_tag);

-- Application users
CREATE TABLE IF NOT EXISTS app_users (
    id SERIAL PRIMARY KEY,
    email VARCHAR(255) NOT NULL,
    full_name VARCHAR(255),
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL,
    access_tags JSONB NOT NULL,
    is_active BOOLEAN,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints
        WHERE table_name = 'app_users' AND constraint_name = 'app_users_email_key'
    ) THEN
        ALTER TABLE app_users
            ADD CONSTRAINT app_users_email_key UNIQUE (email);
    END IF;
END$$;
CREATE INDEX IF NOT EXISTS idx_app_users_email ON app_users(email);

-- Home tabs and memberships
CREATE TABLE IF NOT EXISTS home_tabs (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    tab_order INTEGER,
    description TEXT,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints
        WHERE table_name = 'home_tabs' AND constraint_name = 'home_tabs_name_key'
    ) THEN
        ALTER TABLE home_tabs
            ADD CONSTRAINT home_tabs_name_key UNIQUE (name);
    END IF;
END$$;
CREATE INDEX IF NOT EXISTS idx_home_tabs_name ON home_tabs(name);

CREATE TABLE IF NOT EXISTS home_tab_memberships (
    id SERIAL PRIMARY KEY,
    tab_id INTEGER NOT NULL,
    agent_id INTEGER NOT NULL,
    agent_order INTEGER,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints
        WHERE table_name = 'home_tab_memberships' AND constraint_name = 'uq_home_tab_agent'
    ) THEN
        ALTER TABLE home_tab_memberships
            ADD CONSTRAINT uq_home_tab_agent UNIQUE (tab_id, agent_id);
    END IF;
END$$;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints
        WHERE table_name = 'home_tab_memberships' AND constraint_name = 'home_tab_memberships_tab_id_fkey'
    ) THEN
        ALTER TABLE home_tab_memberships
            ADD CONSTRAINT home_tab_memberships_tab_id_fkey
                FOREIGN KEY (tab_id) REFERENCES home_tabs(id) ON DELETE CASCADE;
    END IF;
END$$;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints
        WHERE table_name = 'home_tab_memberships' AND constraint_name = 'home_tab_memberships_agent_id_fkey'
    ) THEN
        ALTER TABLE home_tab_memberships
            ADD CONSTRAINT home_tab_memberships_agent_id_fkey
                FOREIGN KEY (agent_id) REFERENCES agents(id) ON DELETE CASCADE;
    END IF;
END$$;
CREATE INDEX IF NOT EXISTS idx_home_tab_memberships_tab ON home_tab_memberships(tab_id);
CREATE INDEX IF NOT EXISTS idx_home_tab_memberships_agent ON home_tab_memberships(agent_id);

-- Integration configs (matches backend.models.IntegrationConfig)
CREATE TABLE IF NOT EXISTS integration_configs (
    id SERIAL PRIMARY KEY,
    integration_name VARCHAR(100) NOT NULL,
    display_name VARCHAR(255),
    description TEXT,
    config_schema JSONB,
    auth_type VARCHAR(50),
    is_enabled BOOLEAN,
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints
        WHERE table_name = 'integration_configs' AND constraint_name = 'integration_configs_integration_name_key'
    ) THEN
        ALTER TABLE integration_configs
            ADD CONSTRAINT integration_configs_integration_name_key UNIQUE (integration_name);
    END IF;
END$$;

-- Report lineage
CREATE TABLE IF NOT EXISTS report_lineage (
    id SERIAL PRIMARY KEY,
    report_id INTEGER NOT NULL,
    report_uuid UUID,
    service_id VARCHAR(255),
    service_title VARCHAR(255),
    service_role VARCHAR(255),
    service_url VARCHAR(500),
    entity_set_id VARCHAR(255),
    entity_set_label VARCHAR(255),
    entity_set_description TEXT,
    ingested_at TIMESTAMP,
    updated_at TIMESTAMP
);
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints
        WHERE table_name = 'report_lineage' AND constraint_name = 'report_lineage_report_id_fkey'
    ) THEN
        ALTER TABLE report_lineage
            ADD CONSTRAINT report_lineage_report_id_fkey
                FOREIGN KEY (report_id) REFERENCES reports(id);
    END IF;
END$$;
CREATE UNIQUE INDEX IF NOT EXISTS ix_report_lineage_report_id ON report_lineage(report_id);
CREATE INDEX IF NOT EXISTS idx_report_lineage_service ON report_lineage(service_id);
CREATE INDEX IF NOT EXISTS idx_report_lineage_entity_set ON report_lineage(entity_set_id);

-- Link CAQs to reports
ALTER TABLE caqs
    ADD COLUMN IF NOT EXISTS report_id INTEGER;
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.table_constraints
        WHERE table_name = 'caqs' AND constraint_name = 'caqs_report_id_fkey'
    ) THEN
        ALTER TABLE caqs
            ADD CONSTRAINT caqs_report_id_fkey
                FOREIGN KEY (report_id) REFERENCES reports(id) ON DELETE CASCADE;
    END IF;
END$$;
CREATE INDEX IF NOT EXISTS idx_caqs_report ON caqs(report_id);

-- Value embeddings indexes
CREATE INDEX IF NOT EXISTS idx_value_embeddings_dataset
    ON value_embeddings(dataset_id);
CREATE INDEX IF NOT EXISTS idx_value_embeddings_column
    ON value_embeddings(dataset_id, column_name);
CREATE UNIQUE INDEX IF NOT EXISTS idx_value_embeddings_value
    ON value_embeddings(dataset_id, column_name, value);

-- Vector documents indexes
CREATE INDEX IF NOT EXISTS idx_vector_collection
    ON vector_documents(collection_name);
CREATE INDEX IF NOT EXISTS idx_vector_doc_type
    ON vector_documents(doc_type);
CREATE INDEX IF NOT EXISTS idx_vector_metadata
    ON vector_documents USING gin (metadata);
