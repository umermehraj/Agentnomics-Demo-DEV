"""
Test the /user_query endpoint with pgvector retrieval

This tests the real-world scenario of AI queries using pgvector
"""

import requests
import json

BASE_URL = "http://localhost:5001"

def test_user_query_endpoint():
    """Test the /user_query endpoint which uses pgvector retrieval"""
    print("=" * 60)
    print("TEST: /user_query Endpoint (Real-World AI Query)")
    print("=" * 60)

    # First, we need to load a report to set up the index
    # This is normally done through the frontend
    print("\n📥 Step 1: Loading QORVO report...")

    try:
        # Load the QORVO report
        load_response = requests.post(
            f"{BASE_URL}/api/load-report",
            json={"report_name": "QORVO"}
        )

        if load_response.status_code == 200:
            print("✅ QORVO report loaded successfully")
        else:
            print(f"⚠️  Load failed: {load_response.status_code} - {load_response.text}")
            print("   Note: This is expected if report doesn't exist or endpoint changed")

    except Exception as e:
        print(f"⚠️  Load request failed: {e}")
        print("   Continuing anyway - trying direct query...")

    # Now test the user_query endpoint with a question
    print("\n🔍 Step 2: Querying with AI (should use pgvector)...")

    test_queries = [
        "What are the top 5 SKUs by price?",
        "Tell me about pricing agreements",
        "What is the available quantity for high-value items?"
    ]

    for i, question in enumerate(test_queries, 1):
        print(f"\n--- Query {i} ---")
        print(f"Question: '{question}'")

        try:
            response = requests.post(
                f"{BASE_URL}/user_query",
                json={"question": question},
                timeout=30
            )

            if response.status_code == 200:
                result = response.json()
                print(f"✅ Response received")
                print(f"   Response type: {result.get('response_type', 'unknown')}")

                # Show responses
                if result.get('response_type') == 'multi':
                    responses = result.get('responses', [])
                    print(f"   Components: {len(responses)}")
                    for j, resp in enumerate(responses, 1):
                        resp_type = resp.get('type', 'unknown')
                        print(f"      [{j}] {resp_type}", end='')
                        if resp_type == 'text':
                            content = resp.get('content', '')
                            preview = content[:100] + '...' if len(content) > 100 else content
                            print(f": {preview}")
                        elif resp_type == 'table':
                            title = resp.get('title', 'Untitled')
                            rows = len(resp.get('rows', []))
                            print(f": {title} ({rows} rows)")
                        elif resp_type == 'echart':
                            title = resp.get('title', 'Untitled')
                            print(f": {title}")
                        else:
                            print()

            else:
                print(f"❌ Request failed: {response.status_code}")
                print(f"   Response: {response.text[:200]}")

        except requests.exceptions.Timeout:
            print(f"⏱️  Request timed out (query may be too slow)")

        except Exception as e:
            print(f"❌ Error: {e}")

    print("\n" + "=" * 60)


def check_server_logs():
    """Reminder to check server logs for pgvector usage"""
    print("\n" + "=" * 60)
    print("📋 CHECK SERVER LOGS")
    print("=" * 60)
    print("\nLook for these log messages in your Flask server output:")
    print("  ✅ '[pgvector] Retrieved X documents from Y collection(s)'")
    print("  ⚠️  '[pgvector] Error: ..., falling back to filesystem'")
    print("  ⚠️  '[filesystem] Retrieved X documents'")
    print("\nThis tells you which retrieval method was used.")
    print("=" * 60)


if __name__ == '__main__':
    print("\n🚀 Testing pgvector Integration via API\n")

    try:
        test_user_query_endpoint()
        check_server_logs()

        print("\n✅ API test completed!")
        print("\n💡 To see if pgvector was used, check your backend server logs above")

    except Exception as e:
        print(f"\n❌ Test failed: {e}")
        import traceback
        traceback.print_exc()
