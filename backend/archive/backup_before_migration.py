"""
Backup Database Before Vector Migration

This script creates a backup of:
1. PostgreSQL database (full dump)
2. vector_documents table specifically
3. Backup metadata

These backups allow rollback if migration fails.
"""

import os
import subprocess
from pathlib import Path
from datetime import datetime
import psycopg2
from dotenv import load_dotenv
import json

# Load environment variables
project_root = Path(__file__).parent.parent
load_dotenv(dotenv_path=project_root / '.env')

# Database configuration
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '5432')
DB_NAME = os.getenv('DB_NAME', 'agentnomics')
DB_USER = os.getenv('DB_USER', 'postgres')
DB_PASSWORD = os.getenv('DB_PASSWORD', 'agentnomics_password')

# Backup directory
BACKUP_DIR = project_root / 'backups'
BACKUP_DIR.mkdir(exist_ok=True)

# Timestamp for backup files
TIMESTAMP = datetime.now().strftime('%Y%m%d_%H%M%S')


def get_db_connection():
    """Get PostgreSQL database connection"""
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD
    )


def backup_vector_documents_table():
    """
    Backup vector_documents table to JSON file
    This is a lightweight backup of just the vector data
    """
    print("\n" + "=" * 60)
    print("Backing up vector_documents table...")
    print("=" * 60)

    try:
        conn = get_db_connection()
        cursor = conn.cursor()

        # Get current count
        cursor.execute("SELECT COUNT(*) FROM vector_documents")
        count = cursor.fetchone()[0]
        print(f"Current vector_documents count: {count}")

        if count == 0:
            print("⚠️  No data in vector_documents table to backup")
            conn.close()
            return None

        # Export to JSON (without embeddings to save space)
        cursor.execute("""
            SELECT
                id::text,
                content,
                collection_name,
                doc_type,
                metadata,
                created_at::text
            FROM vector_documents
            ORDER BY collection_name, created_at
        """)

        backup_data = {
            'timestamp': TIMESTAMP,
            'total_documents': count,
            'documents': []
        }

        for row in cursor.fetchall():
            backup_data['documents'].append({
                'id': row[0],
                'content': row[1],
                'collection_name': row[2],
                'doc_type': row[3],
                'metadata': row[4],
                'created_at': row[5]
            })

        # Save to file
        backup_file = BACKUP_DIR / f'vector_documents_{TIMESTAMP}.json'
        with open(backup_file, 'w') as f:
            json.dump(backup_data, f, indent=2)

        file_size_mb = backup_file.stat().st_size / 1024 / 1024
        print(f"✅ Backup saved: {backup_file}")
        print(f"   Size: {file_size_mb:.2f} MB")
        print(f"   Documents: {count}")

        conn.close()
        return backup_file

    except Exception as e:
        print(f"❌ Error backing up vector_documents: {e}")
        return None


def backup_full_database():
    """
    Create full PostgreSQL database dump using pg_dump
    This creates a complete backup that can restore the entire database
    """
    print("\n" + "=" * 60)
    print("Creating full database dump...")
    print("=" * 60)

    backup_file = BACKUP_DIR / f'agentnomics_db_{TIMESTAMP}.sql'

    try:
        # Set password for pg_dump
        env = os.environ.copy()
        env['PGPASSWORD'] = DB_PASSWORD

        # Run pg_dump
        cmd = [
            'pg_dump',
            '-h', DB_HOST,
            '-p', DB_PORT,
            '-U', DB_USER,
            '-d', DB_NAME,
            '-f', str(backup_file),
            '--verbose'
        ]

        print(f"Running: {' '.join(cmd[:7])}...")  # Don't print password
        result = subprocess.run(
            cmd,
            env=env,
            capture_output=True,
            text=True
        )

        if result.returncode == 0:
            file_size_mb = backup_file.stat().st_size / 1024 / 1024
            print(f"✅ Database dump saved: {backup_file}")
            print(f"   Size: {file_size_mb:.2f} MB")
            return backup_file
        else:
            print(f"❌ pg_dump failed: {result.stderr}")
            return None

    except FileNotFoundError:
        print("⚠️  pg_dump not found. Install PostgreSQL client tools:")
        print("   brew install postgresql (macOS)")
        print("   sudo apt-get install postgresql-client (Linux)")
        return None
    except Exception as e:
        print(f"❌ Error creating database dump: {e}")
        return None


def create_backup_metadata(vector_backup, db_backup):
    """
    Create metadata file with backup information and rollback instructions
    """
    metadata_file = BACKUP_DIR / f'backup_metadata_{TIMESTAMP}.json'

    metadata = {
        'timestamp': TIMESTAMP,
        'date': datetime.now().isoformat(),
        'database': {
            'host': DB_HOST,
            'port': DB_PORT,
            'name': DB_NAME
        },
        'backups': {
            'vector_documents': str(vector_backup) if vector_backup else None,
            'full_database': str(db_backup) if db_backup else None
        },
        'rollback_instructions': {
            'vector_documents_only': f"python restore_from_backup.py --vector {vector_backup.name if vector_backup else 'N/A'}",
            'full_database': f"psql -h {DB_HOST} -p {DB_PORT} -U {DB_USER} -d {DB_NAME} -f {db_backup.name if db_backup else 'N/A'}"
        }
    }

    with open(metadata_file, 'w') as f:
        json.dump(metadata, f, indent=2)

    print(f"\n✅ Backup metadata saved: {metadata_file}")
    return metadata_file


def main():
    """
    Main backup function
    """
    print("=" * 60)
    print("DATABASE BACKUP BEFORE VECTOR MIGRATION")
    print("=" * 60)
    print(f"Database: {DB_NAME}@{DB_HOST}:{DB_PORT}")
    print(f"Backup directory: {BACKUP_DIR}")
    print(f"Timestamp: {TIMESTAMP}")
    print("=" * 60)

    # Backup vector_documents table (lightweight)
    vector_backup = backup_vector_documents_table()

    # Backup full database (comprehensive)
    db_backup = backup_full_database()

    # Create metadata
    metadata_file = create_backup_metadata(vector_backup, db_backup)

    print("\n" + "=" * 60)
    print("✅ BACKUP COMPLETE!")
    print("=" * 60)

    if vector_backup:
        print(f"\nVector documents backup: {vector_backup.name}")
    if db_backup:
        print(f"Full database backup: {db_backup.name}")

    print(f"\n📁 All backups saved in: {BACKUP_DIR}")

    print("\n" + "=" * 60)
    print("ROLLBACK INSTRUCTIONS")
    print("=" * 60)

    if vector_backup:
        print("\nTo restore just vector_documents table:")
        print(f"  python backend/restore_from_backup.py --vector {vector_backup.name}")

    if db_backup:
        print("\nTo restore entire database:")
        print(f"  PGPASSWORD={DB_PASSWORD} psql -h {DB_HOST} -p {DB_PORT} -U {DB_USER} -d {DB_NAME} -f {db_backup}")

    print("\n⚠️  Keep these backups until migration is verified!")
    print("=" * 60)

    return True


if __name__ == '__main__':
    success = main()
    exit(0 if success else 1)
