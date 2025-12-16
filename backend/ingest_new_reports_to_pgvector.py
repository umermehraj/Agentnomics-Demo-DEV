"""
Ingest New Reports to pgvector

This script ingests the newly added reports into pgvector for semantic search.
It processes CSV files, creates document chunks, generates embeddings, and stores them.
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv
import psycopg2
from psycopg2.extras import RealDictCursor

# Load environment variables
project_root = Path(__file__).parent.parent
load_dotenv(dotenv_path=project_root / '.env')

# Add parent directory to path
sys.path.insert(0, str(project_root / 'backend'))

from csv_ingestion import ingest_tabular_as_documents
from pgvector_store import get_db_connection, store_documents_batch

# Database configuration
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '5432')
DB_NAME = os.getenv('DB_NAME', 'agentnomics')
DB_USER = os.getenv('DB_USER', 'postgres')
DB_PASSWORD = os.getenv('DB_PASSWORD', 'agentnomics_password')


def get_reports_to_ingest(conn):
    """
    Get list of new reports that haven't been ingested to pgvector yet
    """
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    # Get reports that have no documents in pgvector
    cursor.execute("""
        SELECT r.id, r.title, r.original_filename, r.vector_collection_name
        FROM reports r
        WHERE r.id IN (39, 40, 41, 42, 43, 44, 45)
        ORDER BY r.id
    """)

    return cursor.fetchall()


def ingest_report_to_pgvector(conn, report, group_size=3):
    """
    Ingest a single report to pgvector

    Args:
        conn: Database connection
        report: Report record from database
        group_size: Number of rows to group together per document chunk

    Returns:
        Number of documents ingested
    """
    print(f"\nIngesting: {report['title']}")
    print(f"  File: {report['original_filename']}")
    print(f"  Collection: {report['vector_collection_name']}")

    # Find CSV file
    reports_dir = project_root / 'reports'
    csv_path = reports_dir / report['original_filename']

    if not csv_path.exists():
        print(f"  ❌ File not found: {csv_path}")
        return 0

    # Load CSV and create documents
    try:
        print(f"  Loading CSV...")
        documents = ingest_tabular_as_documents(str(csv_path), group_size=group_size)
        print(f"  Created {len(documents)} document chunks")

        if not documents:
            print(f"  ⚠️  No documents created from CSV")
            return 0

        # Convert LlamaIndex documents to dict format for pgvector
        doc_dicts = []
        for doc in documents:
            doc_dicts.append({
                'text': doc.text,
                'metadata': {
                    **doc.metadata,
                    'report_id': report['id'],
                    'report_title': report['title']
                }
            })

        # Check if collection already exists
        cursor = conn.cursor()
        cursor.execute("""
            SELECT COUNT(*) FROM vector_documents
            WHERE collection_name = %s
        """, (report['vector_collection_name'],))

        existing_count = cursor.fetchone()[0]

        if existing_count > 0:
            print(f"  ⚠️  Collection already has {existing_count} documents")
            response = input(f"    Delete existing and re-ingest? (yes/no): ")
            if response.lower() == 'yes':
                cursor.execute("""
                    DELETE FROM vector_documents
                    WHERE collection_name = %s
                """, (report['vector_collection_name'],))
                conn.commit()
                print(f"    Deleted {cursor.rowcount} existing documents")
            else:
                print(f"    Skipping ingestion")
                return 0

        # Store documents in pgvector
        print(f"  Generating embeddings and storing in pgvector...")
        inserted = store_documents_batch(
            conn,
            doc_dicts,
            report['vector_collection_name'],
            doc_type='chunk',
            batch_size=50
        )

        print(f"  ✅ Ingested {inserted} documents")
        return inserted

    except Exception as e:
        print(f"  ❌ Error ingesting report: {e}")
        import traceback
        traceback.print_exc()
        return 0


def main():
    """Main function to ingest new reports"""
    print("=" * 70)
    print("INGEST NEW REPORTS TO PGVECTOR")
    print("=" * 70)
    print(f"Database: {DB_NAME}@{DB_HOST}:{DB_PORT}")
    print("=" * 70)

    try:
        conn = get_db_connection()
        print("\n✅ Database connection established")

        # Get reports to ingest
        reports = get_reports_to_ingest(conn)
        print(f"\nFound {len(reports)} new reports to ingest:\n")

        for report in reports:
            print(f"  - {report['title']} (ID: {report['id']})")

        if not reports:
            print("\n✅ No new reports to ingest")
            return

        print("\n" + "=" * 70)

        total_ingested = 0

        for report in reports:
            ingested = ingest_report_to_pgvector(conn, report, group_size=3)
            total_ingested += ingested

        print("\n" + "=" * 70)
        print(f"✅ COMPLETE! Ingested {total_ingested} total documents")
        print("=" * 70)
        print("\nThe agents should now be able to access these new reports!")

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
    # Check for OpenAI API key
    if not os.getenv('OPENAI_API_KEY'):
        print("❌ Error: OPENAI_API_KEY not found in environment variables")
        print("   Please set it in your .env file")
        sys.exit(1)

    # Confirm before proceeding
    print("\nThis will generate embeddings using OpenAI API (costs will apply).")
    response = input("Continue? (yes/no): ")
    if response.lower() != 'yes':
        print("Operation cancelled.")
        sys.exit(0)

    main()
