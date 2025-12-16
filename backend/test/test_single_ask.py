"""
Simple single test for the /api/langgraph/ask endpoint.

This test:
1. Uploads testing.csv
2. Asks a single question to the endpoint
3. Validates the response
"""

import requests
import json
import time
from datetime import datetime

# Configuration
BASE_URL = "http://localhost:5001"
UPLOAD_ENDPOINT = f"{BASE_URL}/api/ingest/upload-csv"
ASK_ENDPOINT = f"{BASE_URL}/api/langgraph/ask"

# Generate unique timestamp for test isolation
TEST_TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")

def print_header(text):
    """Print formatted header."""
    print(f"\n{'='*70}")
    print(f"  {text}")
    print(f"{'='*70}")

def print_section(text):
    """Print formatted section."""
    print(f"\n{'-'*70}")
    print(f"  {text}")
    print(f"{'-'*70}")

def print_result(status, message, details=None):
    """Print test result."""
    symbol = "✓" if status == "PASS" else "✗" if status == "FAIL" else "⚠"
    print(f"{symbol} [{status}] {message}")
    if details:
        print(f"    {details}")

def cleanup_agent(agent_id):
    """Delete the agent to avoid clutter."""
    print_section("Step 3: Cleaning up")

    delete_endpoint = f"{BASE_URL}/api/agents/{agent_id}"

    try:
        print(f"Deleting agent {agent_id}...")
        response = requests.delete(delete_endpoint, timeout=30)

        if response.status_code in [200, 204]:
            print_result("PASS", f"Agent {agent_id} deleted successfully")
            return True
        else:
            print_result("WARN", f"Delete returned status {response.status_code}", response.text[:100])
            return False
    except Exception as e:
        print_result("WARN", f"Failed to delete agent: {str(e)}")
        return False

def test_single_ask():
    """Test uploading a CSV and asking a single question."""
    print_header("SIMPLE ASK ENDPOINT TEST")

    # Step 1: Upload the CSV file
    print_section("Step 1: Uploading rag_retail_dataset.csv")

    # Read the rag_retail_dataset.csv file
    csv_path = "/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend/test/rag_retail_dataset.csv"

    try:
        with open(csv_path, 'rb') as f:
            csv_content = f.read()
    except Exception as e:
        print_result("FAIL", f"Failed to read CSV file: {str(e)}")
        return False

    dataset_name = f"test_retail_{TEST_TIMESTAMP}"
    files = {'file': (f'{dataset_name}.csv', csv_content)}
    data = {'dataset_name': dataset_name}

    try:
        print(f"Uploading {len(csv_content)} bytes to {UPLOAD_ENDPOINT}")
        print("This may take a minute...")
        response = requests.post(UPLOAD_ENDPOINT, files=files, data=data, timeout=300)
        result = response.json()

        if not result.get("success"):
            print_result("FAIL", f"Upload failed", result.get("error"))
            return None, False

        agent_id = result.get("agent_id")
        table_name = result.get("table_name")

        print_result("PASS", "Upload successful")
        print(f"  Agent ID: {agent_id}")
        print(f"  Table Name: {table_name}")
        print(f"  Rows: {result.get('row_count')}")
        print(f"  Columns: {result.get('column_count')}")

    except Exception as e:
        print_result("FAIL", f"Upload error: {str(e)}")
        return None, False

    # Store agent_id for cleanup later
    test_agent_id = agent_id

    # Brief pause
    time.sleep(2)

    # Step 2: Ask a question
    print_section("Step 2: Asking a question")

    question = "What is the total sales by city?"

    try:
        payload = {
            "question": question,
            "agent_id": agent_id,
            "table_name": table_name
        }

        print(f"Question: {question}")
        print(f"Payload: {json.dumps(payload, indent=2)}")

        response = requests.post(ASK_ENDPOINT, json=payload, timeout=300)
        result = response.json()

        print(f"\nResponse Status Code: {response.status_code}")

        # Check success
        if not result.get("success"):
            print_result("FAIL", f"Query failed", result.get("error"))
            return test_agent_id, False

        print_result("PASS", "Query successful")

        # Print trace
        trace = result.get("trace", [])
        print(f"\n  Execution Trace ({len(trace)} steps):")
        for i, step in enumerate(trace, 1):
            step_name = step.get("step", "Unknown")
            status = "✓" if not step.get("error") else "✗"
            print(f"    {status} Step {i}: {step_name}")
            if step.get("error"):
                print(f"       Error: {step.get('error')}")

        # Print responses
        responses = result.get("responses", [])
        print(f"\n  Responses ({len(responses)} items):")

        for i, resp in enumerate(responses, 1):
            resp_type = resp.get("type", "unknown")
            print(f"    {i}. Type: {resp_type}")

            if resp_type == "text":
                text_content = resp.get("content", "")[:100]
                print(f"       Content: {text_content}...")

            elif resp_type == "table":
                rows = resp.get("rows", [])
                print(f"       Rows: {len(rows)}")
                if rows:
                    print(f"       Columns: {list(rows[0].keys())}")
                    print(f"       First row: {rows[0]}")

            elif resp_type == "echart":
                print(f"       Chart type: {resp.get('chartType', 'unknown')}")

        return test_agent_id, True

    except Exception as e:
        print_result("FAIL", f"Query execution error: {str(e)}")
        import traceback
        traceback.print_exc()
        return test_agent_id, False

if __name__ == "__main__":
    agent_id, success = test_single_ask()

    print_section("Test Result")
    if success:
        print_result("PASS", "All tests passed!")
    else:
        print_result("FAIL", "Test failed")

    # Cleanup
    if agent_id:
        cleanup_agent(agent_id)

    exit(0 if success else 1)
