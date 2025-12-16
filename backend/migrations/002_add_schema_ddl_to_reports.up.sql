-- Migration: Add schema_ddl and data_source_id to reports table
--
-- This migration adds the new fields required for deterministic DDL storage:
-- - schema_ddl: Stores the CREATE TABLE statement directly (not in pgvector)
-- - data_source_id: Foreign key reference for future DataSource abstraction

ALTER TABLE reports
ADD COLUMN schema_ddl TEXT;

ALTER TABLE reports
ADD COLUMN data_source_id INTEGER;

-- Create index on db_table_name for efficient DDL lookups
CREATE INDEX idx_reports_db_table_name ON reports(db_table_name) WHERE db_table_name IS NOT NULL;
