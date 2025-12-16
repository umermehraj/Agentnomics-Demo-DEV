-- Migration: Backfill schema_ddl for existing reports
--
-- This migration copies DDL from ddl_documents table into reports.schema_ddl
-- for all existing reports that don't yet have it. Guarded so it no-ops if
-- ddl_documents was never present.

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'public' AND table_name = 'ddl_documents'
    ) THEN
        UPDATE reports r
        SET schema_ddl = (
          SELECT ddl_text FROM ddl_documents
          WHERE table_name = r.db_table_name
          ORDER BY created_at DESC
          LIMIT 1
        )
        WHERE schema_ddl IS NULL AND db_table_name IS NOT NULL;
    END IF;
END$$;

-- Verify backfill completeness
-- SELECT COUNT(*) as null_count FROM reports
-- WHERE schema_ddl IS NULL AND db_table_name IS NOT NULL;
-- (Should return 0 if backfill successful)
