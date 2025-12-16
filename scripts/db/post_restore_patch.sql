-- Ensure pgvector extension and expected schema exist
CREATE EXTENSION IF NOT EXISTS vector;

ALTER TABLE IF EXISTS vector_documents
    ADD COLUMN IF NOT EXISTS embedding vector(1536);

ALTER TABLE IF EXISTS vector_documents
    ADD COLUMN IF NOT EXISTS normalized_content TEXT;

-- Remove orphaned agent/report links
DELETE FROM agent_reports ar
WHERE NOT EXISTS (SELECT 1 FROM agents a WHERE a.id = ar.agent_id)
   OR NOT EXISTS (SELECT 1 FROM reports r WHERE r.id = ar.report_id);

-- Deduplicate agent-report associations
DELETE FROM agent_reports ar
USING agent_reports ar2
WHERE ar.agent_id = ar2.agent_id
  AND ar.report_id = ar2.report_id
  AND ar.ctid > ar2.ctid;

-- Normalise report storage metadata for local files
UPDATE reports
SET s3_key = 'reports/' || original_filename
WHERE (s3_key IS NULL OR s3_key NOT LIKE 'reports/%')
  AND original_filename IS NOT NULL;

UPDATE reports
SET s3_bucket = 'local'
WHERE s3_bucket IS NULL OR s3_bucket <> 'local';

-- Remove stale local CSV placeholders if the file is missing
DELETE FROM reports
WHERE s3_bucket = 'local'
  AND s3_key LIKE 'reports/%'
  AND original_filename IS NOT NULL
  AND NOT EXISTS (
    SELECT 1
    FROM pg_ls_dir('frontend/public/reports') AS files(filename)
    WHERE filename = original_filename
  );

-- Re-sequence display_order to avoid negative or NULL values
WITH ordered AS (
    SELECT
        agent_id,
        report_id,
        ROW_NUMBER() OVER (
            PARTITION BY agent_id
            ORDER BY created_at, report_id
        ) - 1 AS rn
    FROM agent_reports
)
UPDATE agent_reports ar
SET display_order = ordered.rn
FROM ordered
WHERE ar.agent_id = ordered.agent_id
  AND ar.report_id = ordered.report_id;

-- Helpful VACUUM/ANALYZE after data massaging
ANALYZE agent_reports;
ANALYZE reports;
