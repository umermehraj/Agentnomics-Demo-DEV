#!/usr/bin/env python3
"""Quick test of the query planning fix"""

import requests
import json
import time

BASE_URL = "http://localhost:5001"
TEST_QUERY = "Which store had the highest total sales in the last 12 months?"

def test_query():
    """Test a single query against the fixed implementation"""
    print("\n" + "="*70)
    print("Testing Query Planning Fix")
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

        print(f"Status Code: {response.status_code}")

        if response.status_code == 200:
            result = response.json()
            print("\n✓ SUCCESS: Query executed without InvalidUpdateError!")
            print(f"\nResponse keys: {list(result.keys())}")

            # Check if we got a result
            if "result" in result:
                print(f"✓ Got result: {result['result']}")

            # Check execution trace
            if "execution_trace" in result:
                trace = result["execution_trace"]
                print(f"✓ Execution trace: {len(trace)} steps")
                for i, step in enumerate(trace):
                    print(f"  Step {i+1}: {step}")

            return True
        else:
            print(f"\n✗ FAILED: Status {response.status_code}")
            try:
                error = response.json()
                print(f"Error: {json.dumps(error, indent=2)}")
            except:
                print(f"Response: {response.text}")
            return False

    except requests.exceptions.ConnectionError:
        print("\n✗ FAILED: Could not connect to server")
        return False
    except Exception as e:
        print(f"\n✗ FAILED: {type(e).__name__}: {e}")
        return False

if __name__ == "__main__":
    success = test_query()
    print("\n" + "="*70)
    if success:
        print("✓ Fix validated: Query planning node works without InvalidUpdateError")
    else:
        print("✗ Fix failed: Query planning node still has issues")
    print("="*70 + "\n")
