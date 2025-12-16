-- Migration: Deprecate pgvector DDL Storage
-- Purpose: Drop ddl_documents table as DDL is now stored deterministically in reports.schema_ddl
-- Date: 2025-11-22
--
-- Background:
-- - Phase 0: Added schema_ddl column to reports table
-- - Phase 0: Modified ChromaVectorStore.get_related_ddl() to fetch from Report instead of pgvector
-- - Phase 1: Verified all 56 reports now have schema_ddl populated
-- - Phase 2: Safe to deprecate pgvector DDL storage
--
-- This table is no longer needed:
-- - DDL is now stored directly in reports.schema_ddl
-- - ChromaVectorStore.get_related_ddl() queries Report deterministically
-- - pgvector is now used ONLY for medium-cardinality column value embeddings

-- Drop the ddl_documents table
DROP TABLE IF EXISTS ddl_documents CASCADE;

-- Add comment to reports.schema_ddl to document the change
COMMENT ON COLUMN reports.schema_ddl IS
  'Deterministic DDL storage (replacing pgvector). Stores CREATE TABLE statement for the db_table_name.
   Retrieved by ChromaVectorStore.get_related_ddl() via deterministic database lookup, not pgvector semantic search.';
