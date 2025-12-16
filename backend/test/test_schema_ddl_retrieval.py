"""
Integration test for schema DDL retrieval with normalized table names.

Tests that table name normalization fixes schema_ddl retrieval for agents.
This validates the fix for the issue where "Qamariah_4Week_Salesnodate"
couldn't find its DDL because the table was stored as "data_qamariah_4week_salesnodate".
"""

import sys
import os
import logging

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

# Configure logging to see debug messages
logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

from sql_agent.metaquery.vectorstore.sql_store import SQLVectorStore
from sql_agent.metaquery.vectorstore.chroma_store import ChromaVectorStore

def test_sql_vector_store_normalization():
    """Test that SQLVectorStore normalizes table names correctly."""

    print("\n" + "="*60)
    print("TEST: SQLVectorStore Table Name Normalization")
    print("="*60)

    # Test with mixed-case table name (as passed from API)
    table_name = "Qamariah_4Week_Salesnodate"
    print(f"\nInitializing SQLVectorStore with table_name: {table_name}")

    try:
        store = SQLVectorStore(table_name=table_name)

        # Verify internal table name is normalized
        expected_normalized = "data_qamariah_4week_salesnodate"
        actual_normalized = store.table_name

        print(f"✓ Store initialized successfully")
        print(f"  Input table name: {table_name}")
        print(f"  Stored as: {actual_normalized}")
        print(f"  Expected: {expected_normalized}")

        assert actual_normalized == expected_normalized, \
            f"Table name not normalized: {actual_normalized} != {expected_normalized}"

        print(f"✓ Table name correctly normalized")

        # Try to retrieve DDL (may be empty if no Report record exists)
        ddl_list = store.get_related_ddl("test query")

        print(f"✓ DDL retrieval call succeeded")
        print(f"  DDL found: {len(ddl_list) > 0}")
        if ddl_list:
            print(f"  DDL length: {len(ddl_list[0])} chars")
            print(f"  DDL preview: {ddl_list[0][:100]}...")

        return True

    except Exception as e:
        print(f"✗ Error initializing SQLVectorStore: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_chroma_vector_store_normalization():
    """Test that ChromaVectorStore normalizes table names correctly."""

    print("\n" + "="*60)
    print("TEST: ChromaVectorStore Table Name Normalization")
    print("="*60)

    # Test with mixed-case table name
    table_name = "Qamariah_4Week_Salesnodate"
    print(f"\nInitializing ChromaVectorStore with table_name: {table_name}")

    try:
        store = ChromaVectorStore(table_name=table_name)

        # Verify internal table name is normalized
        expected_normalized = "data_qamariah_4week_salesnodate"
        actual_normalized = store.table_name

        print(f"✓ Store initialized successfully")
        print(f"  Input table name: {table_name}")
        print(f"  Stored as: {actual_normalized}")
        print(f"  Expected: {expected_normalized}")

        assert actual_normalized == expected_normalized, \
            f"Table name not normalized: {actual_normalized} != {expected_normalized}"

        print(f"✓ Table name correctly normalized")

        # Try to retrieve DDL
        ddl_list = store.get_related_ddl("test query")

        print(f"✓ DDL retrieval call succeeded")
        print(f"  DDL found: {len(ddl_list) > 0}")
        if ddl_list:
            print(f"  DDL length: {len(ddl_list[0])} chars")
            print(f"  DDL preview: {ddl_list[0][:100]}...")

        return True

    except Exception as e:
        print(f"✗ Error initializing ChromaVectorStore: {e}")
        import traceback
        traceback.print_exc()
        return False


def test_various_table_names():
    """Test normalization with various table name formats."""

    print("\n" + "="*60)
    print("TEST: Various Table Name Formats")
    print("="*60)

    test_cases = [
        ("Qamariah_4Week_Sales", "data_qamariah_4week_sales"),
        ("sales_data", "data_sales_data"),
        ("UPPER_CASE", "data_upper_case"),
        ("data_already_normalized", "data_already_normalized"),
    ]

    all_passed = True

    for input_name, expected_name in test_cases:
        try:
            print(f"\nTesting: {input_name}")
            store = SQLVectorStore(table_name=input_name)
            actual_name = store.table_name

            if actual_name == expected_name:
                print(f"  ✓ {input_name} → {actual_name}")
            else:
                print(f"  ✗ {input_name} → {actual_name} (expected {expected_name})")
                all_passed = False

        except Exception as e:
            print(f"  ✗ Error: {e}")
            all_passed = False

    return all_passed


if __name__ == "__main__":
    print("\n" + "="*60)
    print("Schema DDL Retrieval Integration Tests")
    print("="*60)

    results = []

    # Run tests
    results.append(("SQLVectorStore Normalization", test_sql_vector_store_normalization()))
    results.append(("ChromaVectorStore Normalization", test_chroma_vector_store_normalization()))
    results.append(("Various Table Names", test_various_table_names()))

    # Summary
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)

    for test_name, passed in results:
        status = "✓ PASSED" if passed else "✗ FAILED"
        print(f"{test_name}: {status}")

    all_passed = all(passed for _, passed in results)

    if all_passed:
        print(f"\n✓ All tests passed!")
        sys.exit(0)
    else:
        print(f"\n✗ Some tests failed")
        sys.exit(1)
