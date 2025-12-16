"""
Test all pgvector functionality
Run: cd backend && python test_pgvector_all.py
"""

import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from backend.pgvector_store import get_vector_store
from backend.sql_agent.metaquery.manager import MetaQueryManager


def test_ddl_operations():
    """Test DDL storage and retrieval"""
    print("=" * 60)
    print("Testing DDL Operations")
    print("=" * 60)

    manager = MetaQueryManager()
    table_name = "test_customers"

    # Get store
    store = get_vector_store()

    # Add DDL statements
    print("\n1. Adding DDL statements...")
    ddl_statements = [
        "CREATE TABLE customers (id INT PRIMARY KEY, name VARCHAR(100))",
        "ALTER TABLE customers ADD COLUMN email VARCHAR(255)",
        "CREATE INDEX idx_customer_name ON customers(name)",
        "ALTER TABLE customers ADD COLUMN created_at TIMESTAMP"
    ]

    for ddl in ddl_statements:
        doc_id = store.add_ddl(table_name, ddl)
        print(f"   ✓ Added: {ddl[:60]}...")

    # Search for related DDL
    print("\n2. Searching for related DDL...")
    query = "add a column to customers"
    results = store.search_ddl(table_name, query, limit=3)

    print(f"   Query: '{query}'")
    print(f"   Results ({len(results)} found):")
    for i, result in enumerate(results, 1):
        print(f"   {i}. {result['text'][:70]}... (distance: {result['distance']:.3f})")

    # Get all DDL
    print("\n3. Getting all DDL for table...")
    all_ddl = store.get_all_ddl_for_table(table_name)
    print(f"   Total DDL statements: {len(all_ddl)}")

    # Cleanup
    print("\n4. Cleaning up...")
    deleted = store.delete_ddl(table_name)
    print(f"   ✓ Deleted {deleted} documents")

    print("\n✅ DDL operations test passed!\n")


def test_document_operations():
    """Test document storage and retrieval"""
    print("=" * 60)
    print("Testing Document Operations")
    print("=" * 60)

    store = get_vector_store()
    collection_name = "test_docs"

    # Store documents
    print("\n1. Storing documents...")
    documents = [
        {"content": "PostgreSQL is a powerful open-source database", "metadata": {"source": "doc1"}},
        {"content": "pgvector enables vector similarity search in PostgreSQL", "metadata": {"source": "doc2"}},
        {"content": "Vector embeddings represent semantic meaning", "metadata": {"source": "doc3"}},
        {"content": "Machine learning models generate embeddings", "metadata": {"source": "doc4"}},
    ]

    count = store.store_documents(collection_name, documents, doc_type="test_chunk")
    print(f"   ✓ Stored {count} documents")

    # Search documents
    print("\n2. Searching documents...")
    query = "database with vector support"
    results = store.search_documents(query, collection_name=collection_name)

    print(f"   Query: '{query}'")
    print(f"   Results ({len(results)} found):")
    for i, result in enumerate(results, 1):
        print(f"   {i}. {result['content'][:70]}... (similarity: {result['similarity']:.3f})")

    # Get collection stats
    print("\n3. Collection statistics...")
    stats = store.get_collection_stats(collection_name)
    print(f"   Total documents: {stats['total_documents']}")
    print(f"   Document types: {stats['doc_types']}")

    # List collections
    print("\n4. Listing collections...")
    collections = store.list_collections()
    print(f"   Collections: {collections}")

    # Cleanup
    print("\n5. Cleaning up...")
    deleted = store.delete_collection(collection_name)
    print(f"   ✓ Deleted {deleted} documents")

    print("\n✅ Document operations test passed!\n")


def test_health_check():
    """Test health check"""
    print("=" * 60)
    print("Testing Health Check")
    print("=" * 60)

    store = get_vector_store()
    health = store.health_check()

    print(f"\nDatabase Status: {health['status']}")
    print(f"Connection: {health.get('database', 'unknown')}")

    if health['status'] == 'healthy':
        print("\n✅ Health check passed!\n")
        return True
    else:
        print(f"\n❌ Health check failed: {health.get('error')}\n")
        return False


if __name__ == "__main__":
    print("\n")
    print("=" * 60)
    print("pgvector Integration Tests")
    print("=" * 60)
    print("\n")

    # Create Flask app context for database access
    import os
    os.environ.setdefault('FLASK_ENV', 'development')

    # Suppress duplicate table warnings
    import warnings
    warnings.filterwarnings('ignore', message='.*already defined for this MetaData instance.*')

    try:
        from server import app

        with app.app_context():
            # Test health check first
            if not test_health_check():
                print("\n❌ Database connection failed. Please check your database configuration.")
                exit(1)

            # Run all tests
            try:
                test_ddl_operations()
                test_document_operations()

                print("=" * 60)
                print("All tests completed successfully!")
                print("=" * 60)

            except Exception as e:
                print(f"\n❌ Test failed with error: {e}")
                import traceback
                traceback.print_exc()
                exit(1)
    except Exception as e:
        # If we can't import server, show error and exit
        print(f"❌ Could not start tests: {e}")
        print("\nMake sure:")
        print("1. PostgreSQL is running")
        print("2. Database tables are created: python setup_pgvector.py")
        print("3. .env file is configured with database credentials")
        import traceback
        traceback.print_exc()
        exit(1)
