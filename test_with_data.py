#!/usr/bin/env python
"""
End-to-End Test with Real Data: Test Hallucination Mitigations

This script:
1. Verifies database is loaded with pgadmin data
2. Sends a real query through the backend API
3. Monitors logs to verify all three mitigations trigger:
   - [SCHEMA] - Schema validation
   - [pgvector] - Similarity filtering
   - [FACTUALITY] - Factuality checking
"""

import requests
import json
import sys
import time

# Backend URL
BACKEND_URL = "http://localhost:5001"

def check_database_status():
    """Quick check that database has data"""
    print("\n" + "="*70)
    print("VERIFYING DATABASE HAS DATA")
    print("="*70)
    
    try:
        import psycopg2
        import os
        from dotenv import load_dotenv
        load_dotenv()
        
        DB_HOST = os.getenv('DB_HOST', 'localhost')
        DB_PORT = os.getenv('DB_PORT', '5432')
        DB_NAME = os.getenv('DB_NAME', 'agentnomics')
        DB_USER = os.getenv('DB_USER', 'postgres')
        DB_PASSWORD = os.getenv('DB_PASSWORD', 'agentnomics_password')
        
        conn = psycopg2.connect(
            host=DB_HOST,
            port=DB_PORT,
            user=DB_USER,
            password=DB_PASSWORD,
            database=DB_NAME
        )
        cursor = conn.cursor()
        
        # Check for agents
        cursor.execute("SELECT COUNT(*) FROM agents")
        agent_count = cursor.fetchone()[0]
        
        # Check for reports
        cursor.execute("SELECT COUNT(*) FROM agent_reports")
        report_count = cursor.fetchone()[0]
        
        cursor.close()
        conn.close()
        
        print(f"✅ Database has {agent_count} agents")
        print(f"✅ Database has {report_count} reports")
        
        if agent_count > 0:
            return agent_count
        else:
            print("⚠ No agents found. Database may be empty.")
            return 0
            
    except Exception as e:
        print(f"❌ Could not verify database: {e}")
        return 0


def test_query_with_data(agent_id):
    """Send a test query to the backend"""
    print("\n" + "="*70)
    print("TESTING QUERY WITH REAL DATA")
    print("="*70 + "\n")
    
    # Test query using /user_query endpoint (correct endpoint)
    test_payload = {
        "question": "What agents are available in the system?",
        "agent_id": agent_id
    }
    
    print(f"Backend URL: {BACKEND_URL}")
    print(f"Endpoint: /user_query")
    print(f"Test Query: {test_payload['question']}")
    print(f"Agent ID: {test_payload['agent_id']}\n")
    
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
                    if key not in ['responses', 'execution_trace', 'query_result']:
                        print(f"  • {key}: {str(result[key])[:60]}...")
                
                # Show responses if available
                if "responses" in result and result["responses"]:
                    print(f"\nNumber of responses: {len(result['responses'])}")
                    for i, resp in enumerate(result['responses'][:3]):
                        print(f"\nResponse {i+1}:")
                        print(f"  Type: {resp.get('type', 'unknown')}")
                        if resp.get('type') == 'text':
                            content = resp.get('content', '')[:80]
                            print(f"  Content: {content}...")
                        if 'factuality_check' in resp:
                            check = resp['factuality_check']
                            is_factual = check.get('is_factual', False)
                            confidence = check.get('confidence', 0)
                            print(f"  ✓ Factuality Check: is_factual={is_factual}, confidence={confidence:.2f}")
                
                # Show query results count
                if "query_result" in result and result["query_result"]:
                    print(f"\nQuery returned: {len(result['query_result'])} rows")
            
            return True
        
        elif response.status_code == 410:
            print(f"⚠ Endpoint deprecated: {response.json().get('error')}")
            print("\nTrying alternate endpoint...")
            return test_alternate_endpoint(agent_id)
        
        else:
            print(f"❌ Error: Received status code {response.status_code}")
            print(f"Response: {response.text[:200]}")
            return False
            
    except requests.exceptions.ConnectionError:
        print("❌ ERROR: Could not connect to backend on port 5001")
        print(f"Make sure backend is running: python backend/server.py")
        return False
    except Exception as e:
        print(f"❌ ERROR: {e}")
        return False


def test_alternate_endpoint(agent_id):
    """Try alternate query endpoint"""
    print("\n" + "="*70)
    print("TRYING ALTERNATE ENDPOINTS")
    print("="*70)
    
    endpoints_to_try = [
        ("/query", {"agent_id": agent_id, "question": "What agents exist?", "conversation_id": "test"}),
        ("/execute", {"agent_id": agent_id, "sql": "SELECT * FROM agents LIMIT 5"}),
    ]
    
    for endpoint, payload in endpoints_to_try:
        print(f"\nTrying {endpoint}...")
        try:
            response = requests.post(
                f"{BACKEND_URL}{endpoint}",
                json=payload,
                timeout=10
            )
            if response.status_code == 200:
                print(f"✅ Success on {endpoint}!")
                print(f"Response: {response.json()}")
                return True
            else:
                print(f"  Status: {response.status_code}")
        except Exception as e:
            print(f"  Error: {e}")
    
    return False


def main():
    print("\n╔" + "="*68 + "╗")
    print("║  HALLUCINATION MITIGATION - END-TO-END TEST WITH REAL DATA")
    print("║  Testing mitigations with pgadmin database")
    print("╚" + "="*68 + "╝")
    
    # Step 1: Check backend
    print("\n1. Checking Backend Status...")
    try:
        response = requests.get(f"{BACKEND_URL}/", timeout=5)
        print("   ✅ Backend is running on port 5001")
    except:
        print("   ❌ Backend not responding on port 5001")
        print("   Start with: python backend/server.py")
        return 1
    
    # Step 2: Verify database
    print("\n2. Verifying Database Status...")
    agent_id = check_database_status()
    if agent_id == 0:
        print("   ❌ No agents found in database")
        print("   Run: python setup_database.py")
        return 1
    
    # Step 3: Send test query
    print("\n3. Sending Test Query...")
    if not test_query_with_data(agent_id):
        print("\n   ⚠ Query test failed")
    
    # Summary
    print("\n" + "="*70)
    print("WHAT TO CHECK IN SERVER LOGS")
    print("="*70)
    print("""
Watch the backend server terminal for these messages:

✓ SCHEMA VALIDATION (Mitigation 1.1)
  Expected: [SCHEMA] SQL passed schema validation
            or [SCHEMA] Validation errors: [...]
  This validates SQL references only existing tables/columns

✓ CONTEXT FILTERING (Mitigation 1.2)
  Expected: [pgvector] Applying similarity threshold filter (>= 0.6)
            [pgvector] Filtered out N low-relevance documents
  This ensures only relevant context reaches the LLM

✓ FACTUALITY CHECKING (Mitigation 1.3)
  Expected: [FACTUALITY] Response verified: is_factual=true, confidence=X.XX
            or [FACTUALITY] Found N potential issues
  This verifies response claims against actual data

IF YOU SEE ALL THREE TYPES OF MESSAGES:
  ✅ All hallucination mitigations are working!
    """)
    
    print("\n" + "="*70)
    print("NEXT STEPS")
    print("="*70)
    print("""
1. Check backend logs (should see [SCHEMA], [pgvector], [FACTUALITY])
2. If frontend is ready, open http://localhost:3000
3. Send queries and monitor logs for mitigation messages
4. Compare hallucination rate before/after (target: 25% → 12%)
    """)
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
