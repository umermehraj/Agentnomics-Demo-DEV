#!/usr/bin/env python3
"""Detailed test of the query planning fix"""

import requests
import json
import time

BASE_URL = "http://localhost:5001"
TEST_QUERY = "Which store had the highest total sales in the last 12 months?"

def test_query_detailed():
    """Test a single query with detailed output"""
    print("\n" + "="*70)
    print("Detailed Query Planning Fix Test")
    print("="*70)
    print(f"\nQuery: {TEST_QUERY}")
    print("-" * 70)

    try:
        # Make the request
        response = requests.post(
            f"{BASE_URL}/api/langgraph/ask",
            json={
                "question": TEST_QUERY,
                "conversation_id": 1,
                "agent_id": 1,
                "table_name": "data_test"
            },
            timeout=60
        )

        print(f"Status Code: {response.status_code}\n")

        if response.status_code == 200:
            result = response.json()

            # Print full response structure
            print("✓ SUCCESS: Query executed without InvalidUpdateError!")
            print("\nFull Response:")
            print(json.dumps(result, indent=2))

            return True
        else:
            print(f"✗ FAILED: Status {response.status_code}")
            print(f"Response: {response.text}")
            return False

    except Exception as e:
        print(f"✗ FAILED: {type(e).__name__}: {e}")
        return False

if __name__ == "__main__":
    test_query_detailed()
