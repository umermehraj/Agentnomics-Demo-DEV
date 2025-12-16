"""
Setup script for pgvector DDL table
Creates the ddl_documents table in PostgreSQL
"""

import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

def setup_database():
    """Create database tables"""
    print("\n" + "=" * 60)
    print("Setting up pgvector DDL Table")
    print("=" * 60 + "\n")

    try:
        from server import app, db
        from backend.models_phase1 import DDLDocument

        with app.app_context():
            print("Creating database tables...")

            # Create all tables defined in SQLAlchemy models
            db.create_all()

            print("✅ Tables created successfully!\n")

            # Verify DDL table exists
            inspector = db.inspect(db.engine)
            tables = inspector.get_table_names()

            if 'ddl_documents' in tables:
                print("✅ ddl_documents table created\n")

                # Show table schema
                columns = inspector.get_columns('ddl_documents')
                print("Table schema:")
                for col in columns:
                    print(f"  - {col['name']:20} {col['type']}")
                print()
            else:
                print("❌ ddl_documents table not found\n")
                return False

            # Check vector_documents too
            if 'vector_documents' in tables:
                print("✅ vector_documents table exists\n")
            else:
                print("⚠️  vector_documents table not found (will be created on first use)\n")

            print("=" * 60)
            print("Setup Complete!")
            print("=" * 60)
            print("\nYou can now:")
            print("1. Run the full test suite: python test_pgvector_all.py")
            print("2. Start the backend server: python server.py\n")

            return True

    except Exception as e:
        print(f"❌ Setup failed: {e}\n")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    import os
    from dotenv import load_dotenv

    # Load environment variables
    load_dotenv()

    success = setup_database()
    sys.exit(0 if success else 1)
