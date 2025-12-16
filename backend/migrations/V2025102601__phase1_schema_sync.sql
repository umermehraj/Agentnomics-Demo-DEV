-- Phase 1 schema synchronization script
-- Ensures recent model additions/changes exist in the production database

BEGIN;

-- Required extensions
CREATE EXTENSION IF NOT EXISTS vector;

-- Existing table adjustments
ALTER TABLE IF EXISTS public.dashboard_tiles
    ADD COLUMN IF NOT EXISTS report_file VARCHAR(500),
    ADD COLUMN IF NOT EXISTS report_path VARCHAR(500);

ALTER TABLE IF EXISTS public.common_prompts
    ADD COLUMN IF NOT EXISTS report_title VARCHAR(255);

-- Workflow system tables
CREATE TABLE IF NOT EXISTS public.workflow_definitions (
    id SERIAL PRIMARY KEY,
    uuid VARCHAR(36) NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    version VARCHAR(50) DEFAULT '1.0.0',
    schema_definition JSONB,
    created_by VARCHAR(255),
    agent_id INTEGER REFERENCES public.agent_categories(id),
    agent_label VARCHAR(255),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_workflow_definitions_agent_id ON public.workflow_definitions(agent_id);
CREATE INDEX IF NOT EXISTS idx_workflow_definitions_uuid ON public.workflow_definitions(uuid);

CREATE TABLE IF NOT EXISTS public.workflow_steps (
    id SERIAL PRIMARY KEY,
    uuid VARCHAR(36) NOT NULL UNIQUE,
    workflow_id INTEGER NOT NULL REFERENCES public.workflow_definitions(id) ON DELETE CASCADE,
    step_name VARCHAR(255) NOT NULL,
    step_type VARCHAR(50) NOT NULL,
    order_index INTEGER NOT NULL,
    field_definitions JSONB,
    execution_config JSONB,
    integration_type VARCHAR(100),
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_workflow_steps_workflow_id ON public.workflow_steps(workflow_id);
CREATE INDEX IF NOT EXISTS idx_workflow_steps_order ON public.workflow_steps(workflow_id, order_index);

CREATE TABLE IF NOT EXISTS public.workflow_executions (
    id SERIAL PRIMARY KEY,
    uuid VARCHAR(36) NOT NULL UNIQUE,
    workflow_id INTEGER NOT NULL REFERENCES public.workflow_definitions(id) ON DELETE CASCADE,
    execution_status VARCHAR(50) NOT NULL DEFAULT 'pending',
    input_parameters JSONB,
    execution_results JSONB,
    started_at TIMESTAMP WITHOUT TIME ZONE,
    completed_at TIMESTAMP WITHOUT TIME ZONE,
    error_log TEXT,
    executed_by VARCHAR(255),
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_workflow_executions_workflow_id ON public.workflow_executions(workflow_id);
CREATE INDEX IF NOT EXISTS idx_workflow_executions_status ON public.workflow_executions(execution_status);

CREATE TABLE IF NOT EXISTS public.workflow_step_executions (
    id SERIAL PRIMARY KEY,
    uuid VARCHAR(36) NOT NULL UNIQUE,
    execution_id INTEGER NOT NULL REFERENCES public.workflow_executions(id) ON DELETE CASCADE,
    step_id INTEGER NOT NULL REFERENCES public.workflow_steps(id) ON DELETE CASCADE,
    step_status VARCHAR(50) NOT NULL DEFAULT 'pending',
    input_data JSONB,
    output_data JSONB,
    started_at TIMESTAMP WITHOUT TIME ZONE,
    completed_at TIMESTAMP WITHOUT TIME ZONE,
    error_message TEXT,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_workflow_step_exec_execution_id ON public.workflow_step_executions(execution_id);
CREATE INDEX IF NOT EXISTS idx_workflow_step_exec_step_id ON public.workflow_step_executions(step_id);
CREATE INDEX IF NOT EXISTS idx_workflow_step_exec_status ON public.workflow_step_executions(step_status);

CREATE TABLE IF NOT EXISTS public.integration_configs (
    id SERIAL PRIMARY KEY,
    integration_name VARCHAR(100) NOT NULL UNIQUE,
    display_name VARCHAR(255),
    description TEXT,
    config_schema JSONB,
    auth_type VARCHAR(50),
    is_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

-- Phase 1 agent hierarchy & content tables
CREATE TABLE IF NOT EXISTS public.agents (
    id SERIAL PRIMARY KEY,
    uuid UUID NOT NULL UNIQUE,
    name VARCHAR(255) NOT NULL,
    label VARCHAR(255) NOT NULL UNIQUE,
    icon VARCHAR(100) DEFAULT 'FileChartColumn',
    description TEXT,
    system_prompt TEXT,
    level INTEGER NOT NULL DEFAULT 0,
    parent_agent_id INTEGER REFERENCES public.agents(id) ON DELETE CASCADE,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT check_agent_level CHECK (level IN (0, 1, 2))
);

CREATE INDEX IF NOT EXISTS idx_agents_parent ON public.agents(parent_agent_id);
CREATE INDEX IF NOT EXISTS idx_agents_level ON public.agents(level);
CREATE INDEX IF NOT EXISTS idx_agents_label ON public.agents(label);

CREATE TABLE IF NOT EXISTS public.agent_home_tabs (
    id SERIAL PRIMARY KEY,
    agent_id INTEGER NOT NULL UNIQUE REFERENCES public.agents(id) ON DELETE CASCADE,
    agent_uuid UUID NOT NULL UNIQUE REFERENCES public.agents(uuid) ON DELETE CASCADE,
    tab_name VARCHAR(100) NOT NULL,
    tab_order INTEGER DEFAULT 0,
    agent_order INTEGER DEFAULT 0,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_agent_home_tabs_name ON public.agent_home_tabs(tab_name);
CREATE INDEX IF NOT EXISTS idx_agent_home_tabs_uuid ON public.agent_home_tabs(agent_uuid);
CREATE INDEX IF NOT EXISTS idx_agent_home_tabs_order ON public.agent_home_tabs(tab_name, tab_order, agent_order);

CREATE TABLE IF NOT EXISTS public.home_tabs (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    tab_order INTEGER DEFAULT 0,
    description TEXT,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_home_tabs_name ON public.home_tabs(name);

CREATE TABLE IF NOT EXISTS public.home_tab_memberships (
    id SERIAL PRIMARY KEY,
    tab_id INTEGER NOT NULL REFERENCES public.home_tabs(id) ON DELETE CASCADE,
    agent_id INTEGER NOT NULL REFERENCES public.agents(id) ON DELETE CASCADE,
    agent_order INTEGER DEFAULT 0,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_home_tab_agent UNIQUE (tab_id, agent_id)
);

CREATE INDEX IF NOT EXISTS idx_home_tab_memberships_tab ON public.home_tab_memberships(tab_id);
CREATE INDEX IF NOT EXISTS idx_home_tab_memberships_agent ON public.home_tab_memberships(agent_id);

CREATE TABLE IF NOT EXISTS public.reports (
    id SERIAL PRIMARY KEY,
    uuid UUID NOT NULL UNIQUE,
    title VARCHAR(255) NOT NULL,
    original_filename VARCHAR(255) NOT NULL,
    s3_key VARCHAR(500) NOT NULL,
    s3_bucket VARCHAR(255) DEFAULT 'agentnomics-files-20251007-222827',
    s3_region VARCHAR(50) DEFAULT 'us-west-2',
    db_table_name VARCHAR(255),
    db_schema VARCHAR(100) DEFAULT 'public',
    description TEXT,
    icon VARCHAR(100) DEFAULT 'FileSpreadsheet',
    row_count INTEGER,
    column_count INTEGER,
    columns JSONB,
    vector_collection_name VARCHAR(255),
    file_size_bytes BIGINT,
    file_hash VARCHAR(64),
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_reports_s3_key ON public.reports(s3_key);
CREATE INDEX IF NOT EXISTS idx_reports_db_table ON public.reports(db_table_name);
CREATE INDEX IF NOT EXISTS idx_reports_hash ON public.reports(file_hash);
CREATE INDEX IF NOT EXISTS idx_reports_collection ON public.reports(vector_collection_name);

CREATE TABLE IF NOT EXISTS public.agent_reports (
    agent_id INTEGER NOT NULL REFERENCES public.agents(id) ON DELETE CASCADE,
    report_id INTEGER NOT NULL REFERENCES public.reports(id) ON DELETE CASCADE,
    display_order INTEGER DEFAULT 0,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (agent_id, report_id)
);

CREATE INDEX IF NOT EXISTS idx_agent_reports_order ON public.agent_reports(agent_id, display_order);
CREATE INDEX IF NOT EXISTS idx_agent_reports_report ON public.agent_reports(report_id);

CREATE TABLE IF NOT EXISTS public.dashboard_tiles_v2 (
    id SERIAL PRIMARY KEY,
    uuid UUID NOT NULL UNIQUE,
    agent_id INTEGER NOT NULL REFERENCES public.agents(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    description TEXT,
    query TEXT NOT NULL,
    query_type VARCHAR(20) DEFAULT 'natural',
    variables JSONB DEFAULT '{}'::jsonb,
    chart_type VARCHAR(50),
    chart_config JSONB,
    tab_number INTEGER DEFAULT 0,
    tab_name VARCHAR(100),
    group_number INTEGER DEFAULT 0,
    order_index INTEGER DEFAULT 0,
    cached_result JSONB,
    cache_expires_at TIMESTAMP WITHOUT TIME ZONE,
    last_executed TIMESTAMP WITHOUT TIME ZONE,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT check_dashboard_tiles_v2_query_type CHECK (query_type IN ('natural', 'sql'))
);

CREATE INDEX IF NOT EXISTS idx_tiles_agent ON public.dashboard_tiles_v2(agent_id);
CREATE INDEX IF NOT EXISTS idx_tiles_tab ON public.dashboard_tiles_v2(agent_id, tab_number);
CREATE INDEX IF NOT EXISTS idx_tiles_order ON public.dashboard_tiles_v2(agent_id, tab_number, group_number, order_index);

CREATE TABLE IF NOT EXISTS public.caqs (
    id SERIAL PRIMARY KEY,
    uuid UUID NOT NULL UNIQUE,
    agent_id INTEGER NOT NULL REFERENCES public.agents(id) ON DELETE CASCADE,
    name VARCHAR(255) NOT NULL,
    prompt TEXT NOT NULL,
    variables JSONB DEFAULT '{}'::jsonb,
    category VARCHAR(100),
    order_index INTEGER DEFAULT 0,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_caqs_agent ON public.caqs(agent_id);
CREATE INDEX IF NOT EXISTS idx_caqs_category ON public.caqs(category);
CREATE INDEX IF NOT EXISTS idx_caqs_order ON public.caqs(agent_id, category, order_index);

CREATE TABLE IF NOT EXISTS public.vector_documents (
    id UUID PRIMARY KEY,
    content TEXT NOT NULL,
    embedding vector(1536),
    collection_name VARCHAR(255) NOT NULL,
    doc_type VARCHAR(50),
    metadata JSONB,
    created_at TIMESTAMP WITHOUT TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_vector_collection ON public.vector_documents(collection_name);
CREATE INDEX IF NOT EXISTS idx_vector_doc_type ON public.vector_documents(doc_type);
CREATE INDEX IF NOT EXISTS idx_vector_metadata ON public.vector_documents USING gin (metadata);

COMMIT;

