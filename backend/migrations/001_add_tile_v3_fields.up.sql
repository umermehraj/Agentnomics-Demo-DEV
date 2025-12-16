-- Migration: Add DashboardTileV3 fields to dashboard_tiles_v2 table
--
-- This migration adds the new fields required for the tile generator:
-- - generated_sql: Stores the validated SQL query
-- - chart_template: Stores the ECharts blueprint
-- - sql_generation_attempt: Tracks retry attempts

ALTER TABLE dashboard_tiles_v2
ADD COLUMN generated_sql TEXT;

ALTER TABLE dashboard_tiles_v2
ADD COLUMN sql_generation_attempt INTEGER DEFAULT 0;

ALTER TABLE dashboard_tiles_v2
ADD COLUMN chart_template JSONB;
