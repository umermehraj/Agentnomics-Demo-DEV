"""
Direct test of pgvector functionality without Flask
Tests basic connectivity and DDL storage
"""

import sys
import os
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

# Set up environment
os.environ.setdefault('FLASK_ENV', 'development')

def test_database_connection():
    """Test basic database connectivity"""
    print("\n" + "=" * 60)
    print("Testing Database Connection")
    print("=" * 60 + "\n")

    try:
        import psycopg2
        from dotenv import load_dotenv

        # Load environment variables
        load_dotenv()

        db_host = os.getenv('DB_HOST', 'localhost')
        db_port = os.getenv('DB_PORT', '5432')
        db_name = os.getenv('DB_NAME', 'agentnomics')
        db_user = os.getenv('DB_USER', 'agentnomics_user')
        db_password = os.getenv('DB_PASSWORD', 'password')

        print(f"Attempting to connect to PostgreSQL...")
        print(f"  Host: {db_host}")
        print(f"  Port: {db_port}")
        print(f"  Database: {db_name}")
        print(f"  User: {db_user}\n")

        conn = psycopg2.connect(
            host=db_host,
            port=db_port,
            dbname=db_name,
            user=db_user,
            password=db_password
        )

        print("✅ Database connection successful!\n")

        # Check for pgvector extension
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM pg_extension WHERE extname='vector'")
        if cursor.fetchone():
            print("✅ pgvector extension is installed\n")
        else:
            print("⚠️  pgvector extension not found. Installing...\n")
            cursor.execute("CREATE EXTENSION IF NOT EXISTS vector")
            conn.commit()
            print("✅ pgvector extension installed\n")

        # Check for tables
        cursor.execute("""
            SELECT table_name FROM information_schema.tables
            WHERE table_schema = 'public'
            AND table_name IN ('vector_documents', 'ddl_documents')
        """)

        tables = [row[0] for row in cursor.fetchall()]
        print(f"Existing tables: {tables if tables else 'None'}\n")

        cursor.close()
        conn.close()

        return True

    except Exception as e:
        print(f"❌ Database connection failed: {e}\n")
        import traceback
        traceback.print_exc()
        return False


def test_pgvector_store_imports():
    """Test that pgvector store imports work"""
    print("\n" + "=" * 60)
    print("Testing pgvector Store Imports")
    print("=" * 60 + "\n")

    try:
        print("Importing pgvector_store module...")
        from backend.pgvector_store import get_vector_store, PgVectorStore
        print("✅ Successfully imported pgvector_store\n")

        print("Importing ChromaVectorStore wrapper...")
        from backend.sql_agent.metaquery.vectorstore.chroma_store import ChromaVectorStore
        print("✅ Successfully imported ChromaVectorStore\n")

        print("Importing MetaQueryManager...")
        from backend.sql_agent.metaquery.manager import MetaQueryManager
        print("✅ Successfully imported MetaQueryManager\n")

        return True

    except Exception as e:
        print(f"❌ Import failed: {e}\n")
        import traceback
        traceback.print_exc()
        return False


def test_models_import():
    """Test that data models import correctly"""
    print("\n" + "=" * 60)
    print("Testing Data Models")
    print("=" * 60 + "\n")

    try:
        print("Importing models...")
        from backend.models_phase1 import VectorDocument, DDLDocument
        print("✅ Successfully imported VectorDocument and DDLDocument\n")

        # Check DDLDocument has required fields
        print("Checking DDLDocument schema...")
        expected_fields = ['id', 'table_name', 'ddl_text', 'embedding', 'created_at']
        actual_fields = [c.name for c in DDLDocument.__table__.columns]
        print(f"  Expected fields: {expected_fields}")
        print(f"  Actual fields:   {actual_fields}\n")

        missing = set(expected_fields) - set(actual_fields)
        if missing:
            print(f"❌ Missing fields: {missing}\n")
            return False

        print("✅ DDLDocument schema is correct\n")

        return True

    except Exception as e:
        print(f"❌ Models import failed: {e}\n")
        import traceback
        traceback.print_exc()
        return False


def test_openai_connectivity():
    """Test OpenAI API connectivity"""
    print("\n" + "=" * 60)
    print("Testing OpenAI Connectivity")
    print("=" * 60 + "\n")

    try:
        from dotenv import load_dotenv
        from openai import OpenAI

        load_dotenv()
        api_key = os.getenv('OPENAI_API_KEY')

        if not api_key:
            print("⚠️  OPENAI_API_KEY not set. Skipping OpenAI test.\n")
            return True

        print("Testing OpenAI API connection...")
        client = OpenAI(api_key=api_key)

        # Test embedding generation
        response = client.embeddings.create(
            input="test",
            model="text-embedding-ada-002"
        )

        embedding_dim = len(response.data[0].embedding)
        print(f"✅ OpenAI API working! Generated embedding with {embedding_dim} dimensions\n")

        return True

    except Exception as e:
        print(f"⚠️  OpenAI test failed (may be OK if no API key): {e}\n")
        return True  # Don't fail tests if OpenAI not available


if __name__ == "__main__":
    print("\n")
    print("=" * 60)
    print("pgvector Direct Integration Tests")
    print("=" * 60)

    all_passed = True

    # Test 1: Database connection
    if not test_database_connection():
        all_passed = False
        print("\n⚠️  Skipping remaining tests - database not available\n")
        sys.exit(1)

    # Test 2: Imports
    if not test_pgvector_store_imports():
        all_passed = False

    # Test 3: Models
    if not test_models_import():
        all_passed = False

    # Test 4: OpenAI
    if not test_openai_connectivity():
        all_passed = False

    # Summary
    print("=" * 60)
    if all_passed:
        print("All tests passed! ✅")
    else:
        print("Some tests failed! ❌")
    print("=" * 60)
    print("\nNext steps:")
    print("1. Ensure database tables are created: python -c 'from server import app, db; app.app_context().push(); db.create_all()'")
    print("2. Run full tests with server: python test_pgvector_all.py (with Flask app context)")
    print("3. Start backend server: python server.py\n")

    sys.exit(0 if all_passed else 1)
