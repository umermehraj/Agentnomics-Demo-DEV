"""
Add Missing Reports to Database

This script adds the missing reports for broken agents:
- Compliance Manager: Transfer pricing files
- Transportation Manager: Dashboard and KPI files
- Master Planner: KPI query prompts file

It creates report records and agent_reports associations.
"""

import os
import sys
import json
import hashlib
import pandas as pd
from pathlib import Path
from dotenv import load_dotenv
import psycopg2
from psycopg2.extras import RealDictCursor

# Load environment variables
project_root = Path(__file__).parent.parent
load_dotenv(dotenv_path=project_root / '.env')

# Database configuration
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


def calculate_file_hash(file_path):
    """Calculate SHA-256 hash of a file"""
    sha256 = hashlib.sha256()
    with open(file_path, 'rb') as f:
        for chunk in iter(lambda: f.read(4096), b''):
            sha256.update(chunk)
    return sha256.hexdigest()


def get_csv_metadata(file_path):
    """Get row count, column count, and column metadata from CSV"""
    try:
        df = pd.read_csv(file_path)
        row_count = len(df)
        column_count = len(df.columns)

        columns = []
        for col in df.columns:
            col_info = {
                'name': col,
                'type': str(df[col].dtype)
            }
            columns.append(col_info)

        return row_count, column_count, json.dumps(columns)
    except Exception as e:
        print(f"  Warning: Could not read CSV metadata: {e}")
        return None, None, None


def add_report(conn, file_path, title, description, agent_id, display_order=0):
    """
    Add a single report to the database

    Args:
        conn: Database connection
        file_path: Path to the CSV file in reports/ directory
        title: Report title
        description: Report description
        agent_id: Agent ID to associate with
        display_order: Display order for this agent

    Returns:
        report_id or None if failed
    """
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    # Check if file exists
    full_path = project_root / 'reports' / file_path
    if not full_path.exists():
        print(f"  ❌ File not found: {file_path}")
        return None

    print(f"  Adding report: {title}")
    print(f"    File: {file_path}")

    # Get file metadata
    file_size = full_path.stat().st_size
    file_hash = calculate_file_hash(full_path)
    row_count, column_count, columns = get_csv_metadata(full_path)

    # Generate S3 key and collection name
    s3_key = f"reports/{file_path}"
    vector_collection_name = f"report_{file_path.replace('.csv', '').replace('-', '_').replace(' ', '_')}"

    # Check if report already exists
    cursor.execute("""
        SELECT id FROM reports WHERE original_filename = %s
    """, (file_path,))
    existing = cursor.fetchone()

    if existing:
        print(f"    ⚠️  Report already exists (ID: {existing['id']})")
        report_id = existing['id']
    else:
        # Insert report
        cursor.execute("""
            INSERT INTO reports (
                title, original_filename, s3_key, s3_bucket, s3_region,
                description, icon, row_count, column_count, columns,
                vector_collection_name, file_size_bytes, file_hash
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
        """, (
            title, file_path, s3_key, S3_BUCKET, S3_REGION,
            description, 'FileSpreadsheet', row_count, column_count, columns,
            vector_collection_name, file_size, file_hash
        ))

        report_id = cursor.fetchone()['id']
        print(f"    ✅ Created report (ID: {report_id})")

    # Create or update agent_reports association
    cursor.execute("""
        INSERT INTO agent_reports (agent_id, report_id, display_order)
        VALUES (%s, %s, %s)
        ON CONFLICT (agent_id, report_id) DO UPDATE
        SET display_order = EXCLUDED.display_order
    """, (agent_id, report_id, display_order))

    print(f"    ✅ Associated with agent {agent_id}")

    conn.commit()
    return report_id


def get_agent_by_label(conn, label):
    """Get agent ID by label"""
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    cursor.execute("SELECT id, name FROM agents WHERE label = %s", (label,))
    return cursor.fetchone()


def main():
    """Main function to add missing reports"""
    print("=" * 70)
    print("ADD MISSING REPORTS TO DATABASE")
    print("=" * 70)
    print(f"Database: {DB_NAME}@{DB_HOST}:{DB_PORT}")
    print("=" * 70)

    try:
        conn = get_db_connection()
        print("\n✅ Database connection established\n")

        # Define reports to add
        reports_to_add = [
            # Transportation Manager reports
            {
                'agent_label': 'transportation-manager',
                'reports': [
                    {
                        'file': 'Transportation_Manager_Dashboard_Prompts.csv',
                        'title': 'Transportation Manager Dashboard Prompts',
                        'description': 'Dashboard prompts for transportation manager agent',
                        'display_order': 1
                    },
                    {
                        'file': 'Transportation_Manager_KPI_Dashboard.csv',
                        'title': 'Transportation Manager KPI Dashboard',
                        'description': 'KPI dashboard configuration for transportation metrics',
                        'display_order': 2
                    }
                ]
            },
            # Master Planner reports
            {
                'agent_label': 'master-planner',
                'reports': [
                    {
                        'file': 'Master_Planner_KPI_Query_Prompts.csv',
                        'title': 'Master Planner KPI Query Prompts',
                        'description': 'KPI query prompts for master planner agent',
                        'display_order': 1
                    }
                ]
            },
            # Compliance Manager reports (Transfer Pricing)
            {
                'agent_label': 'compliance-manager',
                'reports': [
                    {
                        'file': 'transfer_pricing_sample_distributor.csv',
                        'title': 'Transfer Pricing - Distributor',
                        'description': 'Transfer pricing data for distributor entities',
                        'display_order': 1
                    },
                    {
                        'file': 'transfer_pricing_sample_india.csv',
                        'title': 'Transfer Pricing - India',
                        'description': 'Transfer pricing data for India operations',
                        'display_order': 2
                    },
                    {
                        'file': 'transfer_pricing_sample_royalty.csv',
                        'title': 'Transfer Pricing - Royalty',
                        'description': 'Transfer pricing royalty agreements',
                        'display_order': 3
                    },
                    {
                        'file': 'transfer_pricing_sample_taiwan.csv',
                        'title': 'Transfer Pricing - Taiwan',
                        'description': 'Transfer pricing data for Taiwan operations',
                        'display_order': 4
                    }
                ]
            }
        ]

        total_added = 0

        for agent_config in reports_to_add:
            agent_label = agent_config['agent_label']
            agent = get_agent_by_label(conn, agent_label)

            if not agent:
                print(f"❌ Agent not found: {agent_label}\n")
                continue

            print(f"Processing Agent: {agent['name']} (ID: {agent['id']})")
            print("-" * 70)

            for report in agent_config['reports']:
                report_id = add_report(
                    conn,
                    file_path=report['file'],
                    title=report['title'],
                    description=report['description'],
                    agent_id=agent['id'],
                    display_order=report['display_order']
                )

                if report_id:
                    total_added += 1

            print()

        print("=" * 70)
        print(f"✅ COMPLETE! Added {total_added} reports")
        print("=" * 70)
        print("\nNext steps:")
        print("1. Upload reports to S3:")
        print("   python backend/upload_reports_to_s3.py")
        print("2. Ingest reports to pgvector:")
        print("   python backend/ingest_reports_to_pgvector.py")

    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        if 'conn' in locals():
            conn.rollback()
        sys.exit(1)

    finally:
        if 'conn' in locals():
            conn.close()


if __name__ == '__main__':
    # Confirm before proceeding
    response = input("\nThis will add missing reports to the database. Continue? (yes/no): ")
    if response.lower() != 'yes':
        print("Operation cancelled.")
        sys.exit(0)

    main()
