-- Migration 006: Seed extension_registry with built-in extensions
-- Currently: CSV only (SAP and Database extensions coming in future phases)

INSERT INTO extension_registry (
    uuid, extension_type, display_name, icon, description,
    config_schema, python_class_path, is_enabled, version
) VALUES (
    gen_random_uuid(),
    'csv',
    'CSV Upload',
    'FileUp',
    'Upload CSV files from S3 or local storage',
    '{"s3_key": "string", "s3_bucket": "string", "original_filename": "string", "file_size_bytes": "integer", "file_hash": "string"}'::jsonb,
    'extensions.csv.CSVExtension',
    true,
    '1.0'
);
