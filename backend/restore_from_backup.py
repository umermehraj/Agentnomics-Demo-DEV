"""
Restore Database from Backup

This script restores vector_documents table from a JSON backup.
Use this if vector migration fails or you need to rollback.
"""

import os
import json
import argparse
from pathlib import Path
import psycopg2
from psycopg2.extras import Json
from dotenv import load_dotenv

# Load environment variables
project_root = Path(__file__).parent.parent
load_dotenv(dotenv_path=project_root / '.env')

# Database configuration
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '5432')
DB_NAME = os.getenv('DB_NAME', 'agentnomics')
DB_USER = os.getenv('DB_USER', 'postgres')
DB_PASSWORD = os.getenv('DB_PASSWORD', 'agentnomics_password')

BACKUP_DIR = project_root / 'backups'


def get_db_connection():
    """Get PostgreSQL database connection"""
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD
    )


def restore_vector_documents(backup_file: Path, clear_existing: bool = True):
    """
    Restore vector_documents table from JSON backup

    Args:
        backup_file: Path to backup JSON file
        clear_existing: If True, delete existing data before restore
    """
    print("=" * 60)
    print("RESTORE VECTOR DOCUMENTS FROM BACKUP")
    print("=" * 60)
    print(f"Backup file: {backup_file}")
    print(f"Clear existing: {clear_existing}")
    print("=" * 60)

    if not backup_file.exists():
        print(f"❌ Backup file not found: {backup_file}")
        return False

    # Load backup data
    try:
        with open(backup_file, 'r') as f:
            backup_data = json.load(f)
    except Exception as e:
        print(f"❌ Error loading backup file: {e}")
        return False

    documents = backup_data.get('documents', [])
    total = backup_data.get('total_documents', len(documents))

    print(f"\nBackup information:")
    print(f"  Timestamp: {backup_data.get('timestamp')}")
    print(f"  Documents: {total}")

    if not documents:
        print("⚠️  No documents in backup file")
        return False

    # Confirm restore
    response = input(f"\nRestore {total} documents? This will {'REPLACE' if clear_existing else 'ADD TO'} existing data. (yes/no): ")
    if response.lower() != 'yes':
        print("Restore cancelled.")
        return False

    # Connect to database
    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Clear existing data if requested
        if clear_existing:
            cursor.execute("DELETE FROM vector_documents")
            deleted = cursor.rowcount
            print(f"\n🗑️  Deleted {deleted} existing documents")

        # Restore documents
        restored = 0
        for i, doc in enumerate(documents, 1):
            try:
                # Note: We don't restore embeddings from backup since they're large
                # You'll need to regenerate embeddings if needed
                cursor.execute("""
                    INSERT INTO vector_documents (
                        content, collection_name, doc_type, metadata
                    ) VALUES (%s, %s, %s, %s)
                """, (
                    doc['content'],
                    doc['collection_name'],
                    doc['doc_type'],
                    Json(doc['metadata'])
                ))
                restored += 1

                if restored % 100 == 0:
                    print(f"  Restored {restored}/{total} documents...")

            except Exception as e:
                print(f"⚠️  Error restoring document {i}: {e}")
                continue

        conn.commit()

        print(f"\n✅ Restored {restored}/{total} documents")
        print(f"⚠️  Note: Embeddings were NOT restored (too large)")
        print(f"   You'll need to regenerate embeddings using:")
        print(f"   python backend/migrate_vectors_to_pgvector.py")

        conn.close()
        return True

    except Exception as e:
        print(f"❌ Error during restore: {e}")
        return False


def list_backups():
    """List available backup files"""
    print("=" * 60)
    print("AVAILABLE BACKUPS")
    print("=" * 60)

    if not BACKUP_DIR.exists():
        print("No backups directory found")
        return

    backups = sorted(BACKUP_DIR.glob('vector_documents_*.json'), reverse=True)

    if not backups:
        print("No vector_documents backups found")
        return

    print(f"\nFound {len(backups)} backup(s):\n")

    for backup in backups:
        try:
            with open(backup, 'r') as f:
                data = json.load(f)

            size_mb = backup.stat().st_size / 1024 / 1024
            docs = data.get('total_documents', 0)
            timestamp = data.get('timestamp', 'unknown')

            print(f"📁 {backup.name}")
            print(f"   Timestamp: {timestamp}")
            print(f"   Documents: {docs}")
            print(f"   Size: {size_mb:.2f} MB\n")

        except:
            print(f"⚠️  {backup.name} (corrupted)\n")


def main():
    parser = argparse.ArgumentParser(description='Restore vector_documents from backup')
    parser.add_argument('--vector', type=str, help='Vector documents backup file name')
    parser.add_argument('--list', action='store_true', help='List available backups')
    parser.add_argument('--keep-existing', action='store_true', help='Keep existing data (don\'t clear)')

    args = parser.parse_args()

    if args.list:
        list_backups()
        return

    if not args.vector:
        print("Error: --vector backup file required")
        print("\nUsage:")
        print("  python restore_from_backup.py --list")
        print("  python restore_from_backup.py --vector vector_documents_20250107_120000.json")
        return

    backup_file = BACKUP_DIR / args.vector

    restore_vector_documents(
        backup_file,
        clear_existing=not args.keep_existing
    )


if __name__ == '__main__':
    main()
