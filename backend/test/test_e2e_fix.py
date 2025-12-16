"""
End-to-end test: Upload fresh agent and query immediately.
Tests the lazy MetaQuery initialization fix.
"""

import requests
import json
import time
from datetime import datetime

BASE_URL = "http://localhost:5001"
UPLOAD_ENDPOINT = f"{BASE_URL}/api/ingest/upload-csv"
ASK_ENDPOINT = f"{BASE_URL}/api/langgraph/ask"

TEST_TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")

def print_header(text):
    print(f"\n{'='*70}")
    print(f"  {text}")
    print(f"{'='*70}")

def print_section(text):
    print(f"\n{'-'*70}")
    print(f"  {text}")
    print(f"{'-'*70}")

def print_result(status, message, details=None):
    symbol = "✓" if status == "PASS" else "✗" if status == "FAIL" else "⚠"
    print(f"{symbol} [{status}] {message}")
    if details:
        print(f"    {details}")

def test_e2e():
    """Upload agent and query immediately."""
    print_header("E2E TEST: Fresh Agent Upload + Query")

    # Step 1: Upload
    print_section("Step 1: Uploading fresh test agent")

    csv_path = "test/testing.csv"
    try:
        with open(csv_path, 'rb') as f:
            csv_content = f.read()
    except Exception as e:
        print_result("FAIL", f"Could not read {csv_path}: {e}")
        return False

    dataset_name = f"e2e_test_{TEST_TIMESTAMP}"
    files = {'file': (f'{dataset_name}.csv', csv_content)}
    data = {'dataset_name': dataset_name}

    try:
        print(f"Uploading {len(csv_content)} bytes")
        response = requests.post(UPLOAD_ENDPOINT, files=files, data=data, timeout=300)
        result = response.json()

        if not result.get("success"):
            print_result("FAIL", f"Upload failed", result.get("error"))
            return False

        agent_id = result.get("agent_id")
        table_name = result.get("table_name")

        print_result("PASS", "Upload successful")
        print(f"  Agent ID: {agent_id}")
        print(f"  Table: {table_name}")
        print(f"  Rows: {result.get('row_count')}, Columns: {result.get('column_count')}")

    except Exception as e:
        print_result("FAIL", f"Upload error: {str(e)}")
        return False

    # Brief pause
    time.sleep(2)

    # Step 2: Query immediately
    print_section("Step 2: Querying the fresh agent")

    question = "What are the top 5 products by total revenue?"

    try:
        payload = {
            "question": question,
            "agent_id": agent_id,
            "table_name": table_name
        }

        print(f"Question: {question}")
        print(f"Agent: {agent_id}, Table: {table_name}")

        response = requests.post(ASK_ENDPOINT, json=payload, timeout=300)
        result = response.json()

        # Check success
        if not result.get("success"):
            print_result("FAIL", f"Query failed", result.get("error"))
            return False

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

        return True

    except Exception as e:
        print_result("FAIL", f"Query error: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_e2e()

    print_section("Final Result")
    if success:
        print_result("PASS", "E2E test PASSED - Lazy MetaQuery initialization working!")
    else:
        print_result("FAIL", "E2E test FAILED")

    exit(0 if success else 1)
