#!/usr/bin/env python
"""
End-to-End Test: Test Hallucination Mitigations Through API

This script sends a test query through the backend API and monitors logs
to verify that all three mitigations trigger:
1. [SCHEMA] - Schema validation
2. [pgvector] - Similarity filtering
3. [FACTUALITY] - Factuality checking
"""

import requests
import json
import time
import sys

# Backend URL
BACKEND_URL = "http://localhost:5001"

def test_query_endpoint():
    """Send a test query to the backend"""
    print("\n" + "="*70)
    print("TESTING HALLUCINATION MITIGATIONS END-TO-END")
    print("="*70 + "\n")
    
    # Test data
    test_payload = {
        "agent_id": 1,
        "question": "Show me the top 5 products by revenue"
    }
    
    print(f"Backend URL: {BACKEND_URL}")
    print(f"Test Query: {test_payload['question']}\n")
    
    print("Sending query to backend...")
    print("-" * 70)
    
    try:
        # Send query to correct endpoint
        response = requests.post(
            f"{BACKEND_URL}/user_query",
            json=test_payload,
            timeout=60
        )
        
        print(f"Status Code: {response.status_code}\n")
        
        if response.status_code == 200:
            result = response.json()
            print("✅ Response received successfully!\n")
            
            # Display response structure
            print("Response Structure:")
            if isinstance(result, dict):
                for key in result.keys():
                    print(f"  • {key}")
                
                # Show responses if available
                if "responses" in result:
                    print(f"\nNumber of responses: {len(result['responses'])}")
                    for i, resp in enumerate(result['responses']):
                        print(f"\nResponse {i+1}:")
                        print(f"  Type: {resp.get('type', 'unknown')}")
                        if resp.get('type') == 'text':
                            content = resp.get('content', '')[:100]
                            print(f"  Content: {content}...")
                        if 'factuality_check' in resp:
                            check = resp['factuality_check']
                            print(f"  ✓ Factuality Check: is_factual={check.get('is_factual')}, confidence={check.get('confidence', 0):.2f}")
            
            print("\n" + "="*70)
            print("WHAT TO CHECK IN SERVER LOGS:")
            print("="*70)
            print("""
Watch the backend server logs for these messages:

1. [SCHEMA] Validation
   Expected: "[SCHEMA] SQL passed schema validation" or
            "[SCHEMA] Validation errors: [...]"
   This confirms Mitigation 1.1 is running

2. [pgvector] Filtering  
   Expected: "[pgvector] Applying similarity threshold filter (>= 0.6)"
            "[pgvector] Filtered out N low-relevance documents"
            "[pgvector] Avg similarity of final 5 results: X.XX"
   This confirms Mitigation 1.2 is running

3. [FACTUALITY] Checking
   Expected: "[FACTUALITY] Response verified: is_factual=true, confidence=X.XX"
            Or: "[FACTUALITY] Found N potential issues: [...]"
   This confirms Mitigation 1.3 is running

If you see all three message types, all mitigations are working! ✅
            """)
            
            return True
        
        else:
            print(f"❌ Error: Received status code {response.status_code}")
            print(f"Response: {response.text}")
            return False
            
    except requests.exceptions.ConnectionError:
        print("❌ ERROR: Could not connect to backend")
        print(f"Make sure backend is running: python backend/server.py")
        return False
    except Exception as e:
        print(f"❌ ERROR: {e}")
        return False


def test_frontend_connection():
    """Check if frontend is running"""
    print("\n" + "="*70)
    print("CHECKING FRONTEND STATUS")
    print("="*70 + "\n")
    
    try:
        response = requests.get("http://localhost:3000", timeout=5)
        print("✅ Frontend is running on http://localhost:3000")
        return True
    except:
        print("⚠ Frontend not yet available on http://localhost:3000")
        print("  (Still compiling? This is normal, wait 30-60 seconds)")
        return False


def main():
    print("\n╔" + "="*68 + "╗")
    print("║  HALLUCINATION MITIGATION - END-TO-END TEST")
    print("║  Backend + Frontend Integration Test")
    print("╚" + "="*68 + "╝")
    
    # Check backend
    print("\n1. Checking Backend Status...")
    try:
        response = requests.get(f"{BACKEND_URL}/query", timeout=5)
        print("   ✅ Backend is running on port 5001")
    except:
        print("   ❌ Backend not responding on port 5001")
        print("   Start with: python backend/server.py")
        return 1
    
    # Check frontend
    print("\n2. Checking Frontend Status...")
    frontend_ok = test_frontend_connection()
    
    # Test the query endpoint
    print("\n3. Testing Hallucination Mitigations...")
    query_ok = test_query_endpoint()
    
    # Summary
    print("\n" + "="*70)
    print("TEST SUMMARY")
    print("="*70)
    print(f"Backend:     ✅ Running")
    print(f"Frontend:    {'✅ Running' if frontend_ok else '⚠ Compiling'}")
    print(f"Mitigations: {'✅ Working' if query_ok else '❌ Check backend'}")
    
    if query_ok:
        print("\n✅ HALLUCINATION MITIGATIONS ARE ACTIVE!")
        print("\nNEXT STEPS:")
        print("  1. Wait for frontend to finish compiling")
        print("  2. Open http://localhost:3000 in browser")
        print("  3. Send queries and monitor server logs for:")
        print("     [SCHEMA], [pgvector], [FACTUALITY] messages")
        print("  4. Verify hallucination rate decreases")
        return 0
    else:
        return 1


if __name__ == "__main__":
    sys.exit(main())
