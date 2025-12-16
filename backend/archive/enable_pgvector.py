"""
Enable pgvector Extension in PostgreSQL

This script enables the pgvector extension in the PostgreSQL database
and verifies that it's working correctly.
"""

import os
import psycopg2
from pathlib import Path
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


def enable_pgvector():
    """Enable pgvector extension in PostgreSQL"""

    print("=" * 60)
    print("ENABLE PGVECTOR EXTENSION")
    print("=" * 60)
    print(f"Database: {DB_NAME}@{DB_HOST}:{DB_PORT}")
    print("=" * 60)

    try:
        # Connect to database
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            dbname=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD
        )
        print("✅ Database connection established")

        cursor = conn.cursor()

        # Enable pgvector extension
        print("\nEnabling pgvector extension...")
        cursor.execute("CREATE EXTENSION IF NOT EXISTS vector;")
        conn.commit()
        print("✅ pgvector extension enabled")

        # Verify extension is installed
        print("\nVerifying extension...")
        cursor.execute("""
            SELECT extname, extversion
            FROM pg_extension
            WHERE extname = 'vector'
        """)
        result = cursor.fetchone()

        if result:
            ext_name, ext_version = result
            print(f"✅ Extension verified: {ext_name} version {ext_version}")
        else:
            print("❌ Extension not found after installation")
            return False

        # Test vector operations
        print("\nTesting vector operations...")
        cursor.execute("""
            SELECT '[1,2,3]'::vector(3) <-> '[4,5,6]'::vector(3) as distance
        """)
        distance = cursor.fetchone()[0]
        print(f"✅ Vector distance calculation works: {distance}")

        # Check if vector_documents table exists
        print("\nChecking if vector_documents table exists...")
        cursor.execute("""
            SELECT EXISTS (
                SELECT FROM information_schema.tables
                WHERE table_name = 'vector_documents'
            )
        """)
        table_exists = cursor.fetchone()[0]

        if table_exists:
            print("✅ vector_documents table already exists")

            # Check if embedding column exists
            cursor.execute("""
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_name = 'vector_documents'
                AND column_name = 'embedding'
            """)
            col_result = cursor.fetchone()

            if col_result:
                print(f"✅ embedding column exists: {col_result[1]}")
            else:
                print("⚠️  embedding column does not exist - need to run migration")
        else:
            print("⚠️  vector_documents table does not exist - need to run migration")

        conn.close()

        print("\n" + "=" * 60)
        print("✅ PGVECTOR EXTENSION ENABLED SUCCESSFULLY!")
        print("=" * 60)
        print("\nNext steps:")
        print("1. Ensure pgvector Python package is installed:")
        print("   pip install pgvector psycopg2-binary")
        print("2. Run migration to create vector_documents table:")
        print("   python backend/migrate_phase1.py")
        print("3. Migrate existing vector stores:")
        print("   python backend/migrate_vectors_to_pgvector.py")

        return True

    except psycopg2.Error as e:
        print(f"\n❌ Database error: {e}")
        print("\nTroubleshooting:")
        print("1. Ensure PostgreSQL has pgvector extension installed:")
        print("   - For PostgreSQL via Homebrew: brew install pgvector")
        print("   - For apt-based systems: sudo apt install postgresql-14-pgvector")
        print("2. Verify database connection settings in .env file")
        print("3. Ensure you have superuser privileges to create extensions")
        return False

    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == '__main__':
    enable_pgvector()
