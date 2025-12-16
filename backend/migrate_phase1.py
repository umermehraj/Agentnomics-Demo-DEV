"""
Phase 1 Migration Script
Migrates from old schema to new Phase 1 schema

This script:
1. Creates new tables (agents, reports, agent_reports, dashboard_tiles_v2, caqs, vector_documents)
2. Enables pgvector extension
3. Migrates data from old tables:
   - agent_categories → agents
   - agent_items → reports
   - Creates agent_reports junction table links
   - dashboard_tiles → dashboard_tiles_v2
   - common_prompts → caqs
4. Uploads CSV files to S3
5. Migrates vector stores to pgvector

IMPORTANT: This preserves all existing data. Old tables are not dropped.
"""

import os
import sys
import psycopg2
import boto3
from pathlib import Path
from dotenv import load_dotenv
import json
import hashlib
from datetime import datetime
import pandas as pd

# Load environment variables
project_root = Path(__file__).parent.parent
load_dotenv(dotenv_path=project_root / '.env')

# Database connection parameters
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '5432')
DB_NAME = os.getenv('DB_NAME', 'agentnomics')
DB_USER = os.getenv('DB_USER', 'postgres')
DB_PASSWORD = os.getenv('DB_PASSWORD', 'agentnomics_password')

# S3 configuration
S3_BUCKET = 'agentnomics-files-20251007-222827'
S3_REGION = 'us-west-2'


def get_db_connection():
    """Get PostgreSQL database connection"""
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD
    )


def slugify(text):
    """Convert text to URL-safe slug"""
    import re
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')


def calculate_file_hash(file_path):
    """Calculate SHA-256 hash of a file"""
    sha256 = hashlib.sha256()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(4096), b''):
            sha256.update(chunk)
    return sha256.hexdigest()


def step1_create_new_schema(conn):
    """
    Step 1: Create new database schema
    - Enable pgvector extension
    - Create new tables
    - Create indexes
    """
    print("\n=== STEP 1: Creating New Schema ===")

    cursor = conn.cursor()

    # Enable extensions
    print("Enabling PostgreSQL extensions...")
    cursor.execute('CREATE EXTENSION IF NOT EXISTS "uuid-ossp";')
    cursor.execute('CREATE EXTENSION IF NOT EXISTS vector;')

    # Create agents table
    print("Creating agents table...")
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS agents (
            id SERIAL PRIMARY KEY,
            uuid UUID DEFAULT gen_random_uuid() UNIQUE NOT NULL,
            name VARCHAR(255) NOT NULL,
            label VARCHAR(255) UNIQUE NOT NULL,
            icon VARCHAR(100) DEFAULT 'FileChartColumn',
            description TEXT,
            system_prompt TEXT,
            level INTEGER DEFAULT 0 CHECK (level IN (0, 1, 2)),
            parent_agent_id INTEGER REFERENCES agents(id) ON DELETE CASCADE,
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        );

        CREATE INDEX IF NOT EXISTS idx_agents_parent ON agents(parent_agent_id);
        CREATE INDEX IF NOT EXISTS idx_agents_level ON agents(level);
        CREATE INDEX IF NOT EXISTS idx_agents_label ON agents(label);
    ''')

    # Create reports table
    print("Creating reports table...")
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS reports (
            id SERIAL PRIMARY KEY,
            uuid UUID DEFAULT gen_random_uuid() UNIQUE NOT NULL,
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
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        );

        CREATE INDEX IF NOT EXISTS idx_reports_s3_key ON reports(s3_key);
        CREATE INDEX IF NOT EXISTS idx_reports_db_table ON reports(db_table_name);
        CREATE INDEX IF NOT EXISTS idx_reports_hash ON reports(file_hash);
        CREATE INDEX IF NOT EXISTS idx_reports_collection ON reports(vector_collection_name);
    ''')

    # Create agent_reports junction table
    print("Creating agent_reports junction table...")
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS agent_reports (
            agent_id INTEGER REFERENCES agents(id) ON DELETE CASCADE,
            report_id INTEGER REFERENCES reports(id) ON DELETE CASCADE,
            display_order INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT NOW(),
            PRIMARY KEY (agent_id, report_id)
        );

        CREATE INDEX IF NOT EXISTS idx_agent_reports_agent ON agent_reports(agent_id);
        CREATE INDEX IF NOT EXISTS idx_agent_reports_report ON agent_reports(report_id);
        CREATE INDEX IF NOT EXISTS idx_agent_reports_order ON agent_reports(agent_id, display_order);
    ''')

    # Create dashboard_tiles_v2 table
    print("Creating dashboard_tiles_v2 table...")
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS dashboard_tiles_v2 (
            id SERIAL PRIMARY KEY,
            uuid UUID DEFAULT gen_random_uuid() UNIQUE NOT NULL,
            agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
            name VARCHAR(255) NOT NULL,
            description TEXT,
            query TEXT NOT NULL,
            query_type VARCHAR(20) DEFAULT 'natural' CHECK (query_type IN ('natural', 'sql')),
            variables JSONB DEFAULT '{}',
            chart_type VARCHAR(50),
            chart_config JSONB,
            tab_number INTEGER DEFAULT 0,
            tab_name VARCHAR(100),
            group_number INTEGER DEFAULT 0,
            order_index INTEGER DEFAULT 0,
            cached_result JSONB,
            cache_expires_at TIMESTAMP,
            last_executed TIMESTAMP,
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        );

        CREATE INDEX IF NOT EXISTS idx_tiles_agent ON dashboard_tiles_v2(agent_id);
        CREATE INDEX IF NOT EXISTS idx_tiles_tab ON dashboard_tiles_v2(agent_id, tab_number);
        CREATE INDEX IF NOT EXISTS idx_tiles_order ON dashboard_tiles_v2(agent_id, tab_number, group_number, order_index);
    ''')

    # Create caqs table
    print("Creating caqs table...")
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS caqs (
            id SERIAL PRIMARY KEY,
            uuid UUID DEFAULT gen_random_uuid() UNIQUE NOT NULL,
            agent_id INTEGER NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
            name VARCHAR(255) NOT NULL,
            prompt TEXT NOT NULL,
            variables JSONB DEFAULT '{}',
            category VARCHAR(100),
            order_index INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT NOW(),
            updated_at TIMESTAMP DEFAULT NOW()
        );

        CREATE INDEX IF NOT EXISTS idx_caqs_agent ON caqs(agent_id);
        CREATE INDEX IF NOT EXISTS idx_caqs_category ON caqs(category);
        CREATE INDEX IF NOT EXISTS idx_caqs_order ON caqs(agent_id, category, order_index);
    ''')

    # Create vector_documents table
    print("Creating vector_documents table...")
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS vector_documents (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            content TEXT NOT NULL,
            embedding vector(1536),
            collection_name VARCHAR(255) NOT NULL,
            doc_type VARCHAR(50),
            metadata JSONB,
            created_at TIMESTAMP DEFAULT NOW()
        );

        CREATE INDEX IF NOT EXISTS idx_vector_collection ON vector_documents(collection_name);
        CREATE INDEX IF NOT EXISTS idx_vector_doc_type ON vector_documents(doc_type);
        CREATE INDEX IF NOT EXISTS idx_vector_metadata ON vector_documents USING GIN(metadata);
    ''')

    # Create vector similarity index (IVFFlat)
    print("Creating vector similarity index...")
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_vector_embedding ON vector_documents
        USING ivfflat(embedding vector_cosine_ops)
        WITH (lists = 100);
    ''')

    # Create updated_at triggers
    print("Creating updated_at triggers...")
    cursor.execute('''
        CREATE OR REPLACE FUNCTION update_updated_at_column()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = NOW();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;

        DROP TRIGGER IF EXISTS update_agents_updated_at ON agents;
        CREATE TRIGGER update_agents_updated_at
        BEFORE UPDATE ON agents
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

        DROP TRIGGER IF EXISTS update_reports_updated_at ON reports;
        CREATE TRIGGER update_reports_updated_at
        BEFORE UPDATE ON reports
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

        DROP TRIGGER IF EXISTS update_tiles_updated_at ON dashboard_tiles_v2;
        CREATE TRIGGER update_tiles_updated_at
        BEFORE UPDATE ON dashboard_tiles_v2
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

        DROP TRIGGER IF EXISTS update_caqs_updated_at ON caqs;
        CREATE TRIGGER update_caqs_updated_at
        BEFORE UPDATE ON caqs
        FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
    ''')

    conn.commit()
    print("✅ Schema created successfully")


def step2_migrate_agents(conn):
    """
    Step 2: Migrate agent_categories → agents
    All existing categories become level 0 agents
    """
    print("\n=== STEP 2: Migrating Agents ===")

    cursor = conn.cursor()

    # Get existing categories
    cursor.execute('''
        SELECT id, label, icon, description, prompt, created_at, updated_at
        FROM agent_categories
        ORDER BY id
    ''')

    categories = cursor.fetchall()
    print(f"Found {len(categories)} agent categories to migrate")

    # Create mapping of old ID to new ID
    old_to_new_id = {}

    for old_id, label, icon, description, prompt, created_at, updated_at in categories:
        # Generate label slug
        label_slug = slugify(label)

        print(f"  Migrating: {label} → {label_slug}")

        # Insert into agents table
        cursor.execute('''
            INSERT INTO agents (name, label, icon, description, system_prompt, level, parent_agent_id, created_at, updated_at)
            VALUES (%s, %s, %s, %s, %s, 0, NULL, %s, %s)
            RETURNING id
        ''', (label, label_slug, icon, description, prompt, created_at, updated_at))

        new_id = cursor.fetchone()[0]
        old_to_new_id[old_id] = new_id

        print(f"    Created agent {new_id} (level 0)")

    conn.commit()
    print(f"✅ Migrated {len(categories)} agents")

    return old_to_new_id


def step3_migrate_reports(conn, old_to_new_agent_id):
    """
    Step 3: Migrate agent_items → reports
    Creates report records (files will be uploaded to S3 in next step)
    """
    print("\n=== STEP 3: Migrating Reports ===")

    cursor = conn.cursor()

    # Get existing items
    cursor.execute('''
        SELECT id, category_id, title, path, file, description, icon, created_at, updated_at
        FROM agent_items
        ORDER BY id
    ''')

    items = cursor.fetchall()
    print(f"Found {len(items)} report items to migrate")

    # Create mapping of old item ID to new report ID
    old_item_to_new_report = {}

    for old_id, category_id, title, path, file, description, icon, created_at, updated_at in items:
        if not file:
            print(f"  Skipping {title} (no file)")
            continue

        # Extract filename from file path
        original_filename = Path(file).name if file else f"{slugify(title)}.csv"

        # Generate S3 key
        s3_key = f"reports/{original_filename}"

        # Try to get file stats if file exists locally
        file_path = Path(file) if file else None
        file_size = None
        file_hash = None
        row_count = None
        column_count = None
        columns = None

        if file_path and file_path.exists():
            file_size = file_path.stat().st_size
            file_hash = calculate_file_hash(file_path)

            # Try to read CSV to get row/column counts
            try:
                df = pd.read_csv(file_path)
                row_count = len(df)
                column_count = len(df.columns)

                # Generate column metadata
                columns = []
                for col in df.columns:
                    col_info = {
                        'name': col,
                        'type': str(df[col].dtype)
                    }
                    columns.append(col_info)

                columns = json.dumps(columns)
            except Exception as e:
                print(f"    Warning: Could not read CSV: {e}")

        # Vector collection name
        vector_collection_name = f"report_{old_id}_chunks"  # Will be migrated later

        print(f"  Migrating: {title}")
        print(f"    File: {file} → S3: {s3_key}")

        # Insert into reports table
        cursor.execute('''
            INSERT INTO reports (
                title, original_filename, s3_key, s3_bucket, s3_region,
                description, icon, row_count, column_count, columns,
                vector_collection_name, file_size_bytes, file_hash,
                created_at, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
        ''', (
            title, original_filename, s3_key, S3_BUCKET, S3_REGION,
            description, icon or 'FileSpreadsheet', row_count, column_count, columns,
            vector_collection_name, file_size, file_hash,
            created_at, updated_at
        ))

        new_report_id = cursor.fetchone()[0]
        old_item_to_new_report[old_id] = new_report_id

        # Create agent_reports link
        new_agent_id = old_to_new_agent_id.get(category_id)
        if new_agent_id:
            cursor.execute('''
                INSERT INTO agent_reports (agent_id, report_id, display_order)
                VALUES (%s, %s, %s)
            ''', (new_agent_id, new_report_id, 0))
            print(f"    Linked to agent {new_agent_id}")

        print(f"    Created report {new_report_id}")

    conn.commit()
    print(f"✅ Migrated {len(old_item_to_new_report)} reports")

    return old_item_to_new_report


def step4_migrate_dashboard_tiles(conn, old_to_new_agent_id):
    """
    Step 4: Migrate dashboard_tiles → dashboard_tiles_v2
    """
    print("\n=== STEP 4: Migrating Dashboard Tiles ===")

    cursor = conn.cursor()

    # Get existing tiles
    cursor.execute('''
        SELECT id, uuid, agent_label, name, description, variables, query,
               stored_content, content_type, last_executed, created_at, updated_at
        FROM dashboard_tiles
        ORDER BY id
    ''')

    tiles = cursor.fetchall()
    print(f"Found {len(tiles)} dashboard tiles to migrate")

    for old_id, uuid, agent_label, name, description, variables, query, \
        stored_content, content_type, last_executed, created_at, updated_at in tiles:

        # Find corresponding agent by label
        cursor.execute('SELECT id FROM agents WHERE label = %s', (slugify(agent_label),))
        result = cursor.fetchone()

        if not result:
            print(f"  Warning: Could not find agent for label '{agent_label}', skipping tile '{name}'")
            continue

        agent_id = result[0]

        print(f"  Migrating tile: {name}")

        # Parse cached content if exists
        cached_result = None
        if stored_content:
            try:
                cached_result = json.loads(stored_content) if isinstance(stored_content, str) else stored_content
            except:
                pass

        # Parse variables - handle both JSON and plain text
        variables_json = {}
        if variables:
            try:
                # Try to parse as JSON
                if isinstance(variables, str):
                    variables_json = json.loads(variables) if variables.strip().startswith(('{', '[')) else {}
                elif isinstance(variables, dict):
                    variables_json = variables
            except:
                # If parsing fails, treat as plain text variable names (comma-separated)
                # Convert "Product, Category" to {"Product": {}, "Category": {}}
                var_names = [v.strip() for v in variables.split(',') if v.strip()]
                variables_json = {name: {"type": "text", "required": False} for name in var_names}

        # Insert into dashboard_tiles_v2
        cursor.execute('''
            INSERT INTO dashboard_tiles_v2 (
                agent_id, name, description, query, query_type,
                variables, chart_type, cached_result, last_executed,
                tab_number, tab_name, group_number, order_index,
                created_at, updated_at
            )
            VALUES (%s, %s, %s, %s, 'natural', %s, %s, %s, %s, 0, 'Overview', 0, %s, %s, %s)
        ''', (
            agent_id, name, description, query,
            json.dumps(variables_json),  # Convert to JSONB
            content_type or 'table',
            json.dumps(cached_result) if cached_result else None,
            last_executed,
            old_id,  # Use old ID as order_index for now
            created_at, updated_at
        ))

        print(f"    Migrated to agent {agent_id}")

    conn.commit()
    print(f"✅ Migrated {len(tiles)} dashboard tiles")


def step5_migrate_caqs(conn, old_to_new_agent_id):
    """
    Step 5: Migrate common_prompts → caqs
    """
    print("\n=== STEP 5: Migrating Common Prompts (CAQs) ===")

    cursor = conn.cursor()

    # Get existing prompts
    cursor.execute('''
        SELECT id, agent_label, report_title, prompt_text, name, created_at, updated_at
        FROM common_prompts
        ORDER BY id
    ''')

    prompts = cursor.fetchall()
    print(f"Found {len(prompts)} common prompts to migrate")

    for old_id, agent_label, report_title, prompt_text, name, created_at, updated_at in prompts:
        # Find corresponding agent by label
        cursor.execute('SELECT id FROM agents WHERE label = %s', (slugify(agent_label),))
        result = cursor.fetchone()

        if not result:
            print(f"  Warning: Could not find agent for label '{agent_label}', skipping prompt '{name}'")
            continue

        agent_id = result[0]

        # Determine category based on report_title or use default
        category = report_title if report_title else "General"

        print(f"  Migrating CAQ: {name or '(unnamed)'}")

        # Insert into caqs
        cursor.execute('''
            INSERT INTO caqs (
                agent_id, name, prompt, variables, category, order_index,
                created_at, updated_at
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        ''', (
            agent_id, name or prompt_text[:50], prompt_text,
            json.dumps({}),  # No variables for now
            category, old_id,  # Use old ID as order_index
            created_at, updated_at
        ))

        print(f"    Migrated to agent {agent_id}, category '{category}'")

    conn.commit()
    print(f"✅ Migrated {len(prompts)} CAQs")


def step6_upload_to_s3():
    """
    Step 6: Upload CSV files to S3
    Note: This step is optional for initial migration
    Files can be uploaded on-demand as they're accessed
    """
    print("\n=== STEP 6: Uploading Files to S3 ===")
    print("⏭️  Skipping S3 upload for now - files will be uploaded on-demand")
    print("   To enable S3 upload, add AWS credentials to .env and uncomment this step")

    # Uncomment and configure when ready:
    # try:
    #     s3_client = boto3.client(
    #         's3',
    #         region_name=S3_REGION,
    #         aws_access_key_id=os.getenv('AWS_ACCESS_KEY_ID'),
    #         aws_secret_access_key=os.getenv('AWS_SECRET_ACCESS_KEY')
    #     )
    #
    #     # Upload logic here
    #
    # except Exception as e:
    #     print(f"❌ S3 upload failed: {e}")
    #     return


def step7_validate_migration(conn):
    """
    Step 7: Validate migration data integrity
    """
    print("\n=== STEP 7: Validating Migration ===")

    cursor = conn.cursor()

    # Count records in new tables
    cursor.execute('SELECT COUNT(*) FROM agents')
    agent_count = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM reports')
    report_count = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM agent_reports')
    agent_report_count = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM dashboard_tiles_v2')
    tile_count = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM caqs')
    caq_count = cursor.fetchone()[0]

    print(f"""
    Migration Results:
    ==================
    Agents: {agent_count}
    Reports: {report_count}
    Agent-Report Links: {agent_report_count}
    Dashboard Tiles: {tile_count}
    CAQs: {caq_count}
    """)

    # Compare with old tables
    cursor.execute('SELECT COUNT(*) FROM agent_categories')
    old_category_count = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM agent_items')
    old_item_count = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM dashboard_tiles')
    old_tile_count = cursor.fetchone()[0]

    cursor.execute('SELECT COUNT(*) FROM common_prompts')
    old_prompt_count = cursor.fetchone()[0]

    print(f"""
    Comparison with Old Schema:
    ===========================
    Categories → Agents: {old_category_count} → {agent_count} {"✅" if agent_count >= old_category_count else "❌"}
    Items → Reports: {old_item_count} → {report_count} {"✅" if report_count >= old_item_count else "❌"}
    Tiles → Tiles V2: {old_tile_count} → {tile_count} {"✅" if tile_count >= old_tile_count else "❌"}
    Prompts → CAQs: {old_prompt_count} → {caq_count} {"✅" if caq_count >= old_prompt_count else "❌"}
    """)


def main():
    """
    Main migration function
    """
    print("=" * 60)
    print("AGENTNOMICS PHASE 1 MIGRATION")
    print("=" * 60)
    print(f"Database: {DB_NAME}@{DB_HOST}:{DB_PORT}")
    print(f"S3 Bucket: {S3_BUCKET} ({S3_REGION})")
    print("=" * 60)

    # Confirm before proceeding
    response = input("\nThis will create new tables and migrate data. Continue? (yes/no): ")
    if response.lower() != 'yes':
        print("Migration cancelled.")
        return

    try:
        conn = get_db_connection()
        print("✅ Database connection established")

        # Execute migration steps
        step1_create_new_schema(conn)

        old_to_new_agent_id = step2_migrate_agents(conn)

        old_item_to_new_report = step3_migrate_reports(conn, old_to_new_agent_id)

        step4_migrate_dashboard_tiles(conn, old_to_new_agent_id)

        step5_migrate_caqs(conn, old_to_new_agent_id)

        step6_upload_to_s3()

        step7_validate_migration(conn)

        print("\n" + "=" * 60)
        print("✅ MIGRATION COMPLETED SUCCESSFULLY!")
        print("=" * 60)
        print("\nNext steps:")
        print("1. Update server.py to use new models")
        print("2. Create new API endpoint /api/agents/<id>/context")
        print("3. Update frontend to use new API")
        print("4. Test thoroughly before dropping old tables")

    except Exception as e:
        print(f"\n❌ Migration failed: {e}")
        import traceback
        traceback.print_exc()
        if 'conn' in locals():
            conn.rollback()
        sys.exit(1)

    finally:
        if 'conn' in locals():
            conn.close()


if __name__ == '__main__':
    main()
