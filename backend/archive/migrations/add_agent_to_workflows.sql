-- Migration: Add agent association to workflow_definitions table
-- Date: 2025-09-29
-- Description: Adds agent_id and agent_label columns to support agent-centric workflows

-- Add agent_id column (foreign key to agent_categories)
ALTER TABLE workflow_definitions
ADD COLUMN IF NOT EXISTS agent_id INTEGER,
ADD COLUMN IF NOT EXISTS agent_label VARCHAR(255);

-- Add foreign key constraint
ALTER TABLE workflow_definitions
ADD CONSTRAINT fk_workflow_agent
FOREIGN KEY (agent_id) REFERENCES agent_categories(id) ON DELETE SET NULL;

-- Create index for faster lookups
CREATE INDEX IF NOT EXISTS idx_workflow_agent_id ON workflow_definitions(agent_id);
CREATE INDEX IF NOT EXISTS idx_workflow_agent_label ON workflow_definitions(agent_label);

-- Verify the changes
SELECT column_name, data_type, is_nullable
FROM information_schema.columns
WHERE table_name = 'workflow_definitions'
AND column_name IN ('agent_id', 'agent_label');