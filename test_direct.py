#!/usr/bin/env python3
"""Direct test of the query planning with test dataset"""

import requests
import json
import time

BASE_URL = "http://localhost:5001"

def upload_dataset():
    """Upload a test dataset"""
    print("Uploading test dataset...")

    # Create a CSV with sample data
    csv_data = """category,product,sales,price
Electronics,Laptop,5000,1200
Electronics,Mouse,800,25
Electronics,Keyboard,1200,75
Furniture,Chair,3000,150
Furniture,Table,4500,300
Clothing,Shirt,1500,45
Clothing,Pants,2000,60
Books,Fiction,500,20
Books,Non-Fiction,800,25
Home,Lamp,600,50"""

    files = {
        'file': ('test_data.csv', csv_data),
    }

    response = requests.post(
        f"{BASE_URL}/api/agents/upload",
        files=files,
        data={'table_name': 'test_data'}
    )

    if response.status_code == 200:
        data = response.json()
        agent_id = data.get('agent_id')
        table_name = data.get('table_name')
        print(f"✓ Uploaded - Agent: {agent_id}, Table: {table_name}")
        return agent_id, table_name
    else:
        print(f"✗ Upload failed: {response.status_code}")
        print(response.text)
        return None, None

def test_query(agent_id, table_name, query):
    """Test a single query"""
    print(f"\nTesting query: {query}")
    print("-" * 60)

    try:
        response = requests.post(
            f"{BASE_URL}/api/langgraph/ask",
            json={
                "question": query,
                "conversation_id": 1,
                "agent_id": agent_id,
                "table_name": table_name
            },
            timeout=60
        )

        print(f"Status Code: {response.status_code}")

        if response.status_code == 200:
            result = response.json()
            if result.get('success'):
                print("✓ SUCCESS")
                if result.get('responses'):
                    print(f"Got {len(result['responses'])} responses")
                return True
            else:
                print(f"✗ FAILED: {result.get('error')}")
                return False
        else:
            print(f"✗ FAILED: Status {response.status_code}")
            try:
                error = response.json()
                print(f"Error details: {json.dumps(error, indent=2)}")
            except:
                print(f"Response: {response.text[:500]}")
            return False

    except Exception as e:
        print(f"✗ EXCEPTION: {type(e).__name__}: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    # Upload dataset
    agent_id, table_name = upload_dataset()

    if agent_id and table_name:
        # Test queries
        queries = [
            "What is the total sales by category?",
            "Which product has the highest price?",
            "How many distinct categories are there?"
        ]

        for query in queries:
            test_query(agent_id, table_name, query)
            time.sleep(1)

        # Cleanup
        print("\nCleaning up...")
        requests.delete(f"{BASE_URL}/api/agents/{agent_id}")
        print("Done")
