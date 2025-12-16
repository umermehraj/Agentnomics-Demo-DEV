"""
Test pgvector retrieval integration

This script tests:
1. Direct pgvector search
2. The _retrieve_context_for function from gpt5_tool_calling.py
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from pgvector_store import get_db_connection, search_documents

def test_direct_pgvector_search():
    """Test direct pgvector search"""
    print("=" * 60)
    print("TEST 1: Direct pgvector Search")
    print("=" * 60)

    test_queries = [
        ("QORVO", "pricing and rebates"),
        ("MICROSOFT", "inventory management"),
        ("REBATE-DETAILS", "rebate margins"),
        ("PROCUREMENT-AGENT", "procurement process"),
    ]

    conn = get_db_connection()

    for collection_name, query in test_queries:
        print(f"\n📊 Collection: {collection_name}")
        print(f"🔍 Query: '{query}'")

        try:
            results = search_documents(
                conn,
                query=query,
                collection_name=collection_name,
                limit=3
            )

            if results:
                print(f"✅ Found {len(results)} results")
                for i, result in enumerate(results, 1):
                    print(f"   [{i}] Similarity: {result['similarity']:.4f}")
                    print(f"       Content preview: {result['content'][:100]}...")
            else:
                print(f"⚠️  No results found")

        except Exception as e:
            print(f"❌ Error: {e}")

    conn.close()
    print("\n" + "=" * 60)


def test_gpt5_retrieve_function():
    """Test the _retrieve_context_for function used by AI queries"""
    print("=" * 60)
    print("TEST 2: AI Retrieval Function (_retrieve_context_for)")
    print("=" * 60)

    # Need to set up Flask app context
    from server import app

    with app.app_context():
        # Simulate loading a report (QORVO for example)
        app.config['CURRENT_INDEX_PERSIST_DIR'] = "stores/QORVO"
        app.config['CURRENT_PROMPT_TEMPLATE'] = "You are a helpful assistant."

        # Import the retrieval function
        from gpt5_tool_calling import _retrieve_context_for

        test_queries = [
            "What are the pricing details?",
            "Tell me about rebate agreements",
            "What is the available quantity?"
        ]

        for query in test_queries:
            print(f"\n🔍 Query: '{query}'")

            try:
                context, prompt = _retrieve_context_for(query, top_k=3)

                if context:
                    print(f"✅ Retrieved context ({len(context)} chars)")
                    print(f"   Preview: {context[:200]}...")
                else:
                    print(f"⚠️  No context retrieved")

            except Exception as e:
                print(f"❌ Error: {e}")
                import traceback
                traceback.print_exc()

    print("\n" + "=" * 60)


def test_collection_stats():
    """Check pgvector database statistics"""
    print("=" * 60)
    print("TEST 3: Collection Statistics")
    print("=" * 60)

    from pgvector_store import list_collections, get_collection_stats

    conn = get_db_connection()

    # List all collections
    collections = list_collections(conn)
    print(f"\n📁 Total collections: {len(collections)}")

    # Show top 10 by document count
    collections_sorted = sorted(collections, key=lambda x: x['total_documents'], reverse=True)

    print("\n🔝 Top 10 Collections by Document Count:")
    for i, col in enumerate(collections_sorted[:10], 1):
        print(f"   {i}. {col['collection_name']}: {col['total_documents']} documents")

    # Get detailed stats for a specific collection
    if collections:
        test_collection = collections_sorted[0]['collection_name']
        print(f"\n📊 Detailed stats for '{test_collection}':")
        stats = get_collection_stats(conn, test_collection)
        for key, value in stats.items():
            print(f"   {key}: {value}")

    conn.close()
    print("\n" + "=" * 60)


if __name__ == '__main__':
    print("\n🚀 Starting pgvector Retrieval Tests\n")

    try:
        # Test 1: Direct search
        test_direct_pgvector_search()

        # Test 2: AI retrieval function
        test_gpt5_retrieve_function()

        # Test 3: Stats
        test_collection_stats()

        print("\n✅ All tests completed!")

    except Exception as e:
        print(f"\n❌ Test suite failed: {e}")
        import traceback
        traceback.print_exc()
