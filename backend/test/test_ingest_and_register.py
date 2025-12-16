"""
Test: /ingest_and_register endpoint with SQL query via /api/langgraph/ask
Tests the new SQL-based ingestion pipeline for ingest_and_register.
"""

import requests
import json
import time
from datetime import datetime

BASE_URL = "http://localhost:5001"
INGEST_ENDPOINT = f"{BASE_URL}/ingest_and_register"
ASK_ENDPOINT = f"{BASE_URL}/api/langgraph/ask"
DELETE_AGENT_ENDPOINT = f"{BASE_URL}/api/agents"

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

def test_ingest_and_register_with_query():
    """Test ingest_and_register endpoint and query immediately."""
    print_header("TEST: /ingest_and_register + /api/langgraph/ask")

    # Step 1: Upload via ingest_and_register
    print_section("Step 1: Uploading CSV via /ingest_and_register")

    csv_path = "test/testing.csv"
    try:
        with open(csv_path, 'rb') as f:
            csv_content = f.read()
    except Exception as e:
        print_result("FAIL", f"Could not read {csv_path}: {e}")
        return False

    agent_label = f"test_ingest_and_register_{TEST_TIMESTAMP}"
    files = {'data_file': (f'{agent_label}.csv', csv_content)}
    data = {
        'agent_label': agent_label,
        'report_description': 'Test dataset for ingest_and_register',
        'autoCAQ': 'false',
        'autoDashboard': 'false'
    }

    try:
        print(f"Uploading {len(csv_content)} bytes")
        response = requests.post(INGEST_ENDPOINT, files=files, data=data, timeout=300)
        result = response.json()

        if not result.get("agent_id"):
            print_result("FAIL", f"Ingest failed", result.get("error"))
            return False

        agent_id = result.get("agent_id")
        print_result("PASS", "Ingest successful")
        print(f"  Agent ID: {agent_id}")
        print(f"  Agent Label: {result.get('agent_label')}")
        print(f"  Files processed: {len(result.get('reports', []))}")

    except Exception as e:
        print_result("FAIL", f"Ingest error: {str(e)}")
        return False

    # Brief pause
    time.sleep(2)

    # Step 2: Get table name from ingest result
    # Since ingest_and_register uses SQL pipeline, we need to query the Agent to get table_name
    print_section("Step 2: Retrieving agent details")

    try:
        agent_response = requests.get(f"{BASE_URL}/api/agents/{agent_id}/context", timeout=10)
        agent_data = agent_response.json()

        if agent_response.status_code != 200:
            print_result("FAIL", f"Could not fetch agent details", agent_data.get("error"))
            # Still try to delete the agent
            requests.delete(f"{DELETE_AGENT_ENDPOINT}/{agent_id}", timeout=10)
            return False

        agent_info = agent_data.get("agent", {})
        # Get table_name from first report (Agent's main datasource)
        reports = agent_data.get("reports", [])
        table_name = None
        if reports:
            table_name = reports[0].get("db_table_name")

        print_result("PASS", f"Agent retrieved")
        print(f"  Agent name: {agent_info.get('name')}")
        print(f"  Table name: {table_name}")
        print(f"  Reports: {len(reports)}")

    except Exception as e:
        print_result("FAIL", f"Failed to get agent details: {str(e)}")
        # Still try to delete the agent
        try:
            requests.delete(f"{DELETE_AGENT_ENDPOINT}/{agent_id}", timeout=10)
        except:
            pass
        return False

    # Step 3: Query immediately
    print_section("Step 3: Querying the agent")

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
            # Clean up and return
            requests.delete(f"{DELETE_AGENT_ENDPOINT}/{agent_id}", timeout=10)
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

    except Exception as e:
        print_result("FAIL", f"Query error: {str(e)}")
        import traceback
        traceback.print_exc()
        # Clean up and return
        requests.delete(f"{DELETE_AGENT_ENDPOINT}/{agent_id}", timeout=10)
        return False

    # Step 4: Cleanup - delete the agent
    print_section("Step 4: Cleaning up - deleting agent")

    try:
        delete_response = requests.delete(f"{DELETE_AGENT_ENDPOINT}/{agent_id}", timeout=10)
        if delete_response.status_code == 200:
            print_result("PASS", f"Agent {agent_id} deleted successfully")
        else:
            print_result("WARN", f"Agent deletion returned status {delete_response.status_code}")
    except Exception as e:
        print_result("WARN", f"Failed to delete agent: {str(e)}")

    return True


if __name__ == "__main__":
    success = test_ingest_and_register_with_query()

    print_section("Final Result")
    if success:
        print_result("PASS", "Test PASSED - /ingest_and_register with SQL query working!")
    else:
        print_result("FAIL", "Test FAILED")

    exit(0 if success else 1)
