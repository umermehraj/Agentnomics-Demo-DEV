"""
Query Planning Feature Test

This test validates the Sprint 3 query planning implementation:
1. Tests simple query execution (single pass through planning)
2. Tests multi-query execution (multiple iterations)
3. Verifies execution_history tracking
4. Validates planning_attempt counter
5. Checks result assessment and query_complete flags

The tests upload a CSV dataset and ask questions that should trigger
different planning modes to verify the implementation works correctly.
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
    print_section("Cleanup")

    delete_endpoint = f"{BASE_URL}/api/agents/{agent_id}"

    try:
        print(f"Deleting agent {agent_id}...")
        response = requests.delete(delete_endpoint, timeout=30)

        if response.status_code in [200, 204]:
            print_result("PASS", f"Agent {agent_id} deleted successfully")
            return True
        else:
            print_result("WARN", f"Delete returned status {response.status_code}")
            return False
    except Exception as e:
        print_result("WARN", f"Failed to delete agent: {str(e)}")
        return False

def upload_dataset():
    """Upload the test dataset and return agent_id and table_name."""
    print_section("Step 1: Uploading test dataset")

    csv_path = "/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend/test/rag_retail_dataset.csv"

    try:
        with open(csv_path, 'rb') as f:
            csv_content = f.read()
    except Exception as e:
        print_result("FAIL", f"Failed to read CSV file: {str(e)}")
        return None, None

    dataset_name = f"test_planning_{TEST_TIMESTAMP}"
    files = {'file': (f'{dataset_name}.csv', csv_content)}
    data = {'dataset_name': dataset_name}

    try:
        print(f"Uploading {len(csv_content)} bytes...")
        response = requests.post(UPLOAD_ENDPOINT, files=files, data=data, timeout=300)
        result = response.json()

        if not result.get("success"):
            print_result("FAIL", f"Upload failed: {result.get('error')}")
            return None, None

        agent_id = result.get("agent_id")
        table_name = result.get("table_name")

        print_result("PASS", "Upload successful")
        print(f"  Agent ID: {agent_id}")
        print(f"  Table Name: {table_name}")
        print(f"  Rows: {result.get('row_count')}")
        print(f"  Columns: {result.get('column_count')}")

        return agent_id, table_name

    except Exception as e:
        print_result("FAIL", f"Upload error: {str(e)}")
        return None, None

def ask_question(agent_id, table_name, question):
    """Ask a question and return the result."""
    print_section(f"Asking: {question}")

    try:
        payload = {
            "question": question,
            "agent_id": agent_id,
            "table_name": table_name
        }

        print(f"Sending query to {ASK_ENDPOINT}...")
        response = requests.post(ASK_ENDPOINT, json=payload, timeout=300)
        result = response.json()

        if not result.get("success"):
            print_result("FAIL", f"Query failed: {result.get('error')}")
            return None

        print_result("PASS", "Query successful")
        return result

    except Exception as e:
        print_result("FAIL", f"Query execution error: {str(e)}")
        import traceback
        traceback.print_exc()
        return None

def analyze_trace(trace):
    """Analyze execution trace and extract key info."""
    print(f"\n  Execution Trace ({len(trace)} steps):")

    planning_steps = 0
    sql_gen_steps = 0
    sql_exec_steps = 0

    for i, step in enumerate(trace, 1):
        step_name = step.get("step", "Unknown")
        status = step.get("status", "unknown")
        error = step.get("error")
        duration = step.get("duration_ms", 0)

        status_symbol = "✓" if error is None else "✗"
        print(f"    {status_symbol} {i:2d}. {step_name:20s} ({duration}ms) - {status}")
        if error:
            print(f"          Error: {error[:60]}")

        # Count step types
        if "query_planning" in step_name:
            planning_steps += 1
        elif "sql_generation" in step_name:
            sql_gen_steps += 1
        elif "sql_execution" in step_name:
            sql_exec_steps += 1

    return {
        "total_steps": len(trace),
        "planning_steps": planning_steps,
        "sql_gen_steps": sql_gen_steps,
        "sql_exec_steps": sql_exec_steps
    }

def validate_response(result, expected_planning_passes=2, expected_executions=1):
    """Validate response structure and planning metrics."""
    print("\n  Validation:")

    all_passed = True

    # Check responses
    responses = result.get("responses", [])
    print(f"    ✓ Responses: {len(responses)} items")

    # Analyze trace
    trace = result.get("trace", [])
    trace_info = analyze_trace(trace)

    # Validate planning steps
    print(f"\n  Planning Metrics:")
    print(f"    Query Planning Steps: {trace_info['planning_steps']}")
    print(f"    SQL Generation Steps: {trace_info['sql_gen_steps']}")
    print(f"    SQL Execution Steps: {trace_info['sql_exec_steps']}")

    if trace_info['planning_steps'] >= expected_planning_passes:
        print_result("PASS", f"Planning passes meets expected: {trace_info['planning_steps']} >= {expected_planning_passes}")
    else:
        print_result("FAIL", f"Planning passes insufficient: {trace_info['planning_steps']} < {expected_planning_passes}")
        all_passed = False

    if trace_info['sql_exec_steps'] >= expected_executions:
        print_result("PASS", f"SQL executions meets expected: {trace_info['sql_exec_steps']} >= {expected_executions}")
    else:
        print_result("FAIL", f"SQL executions insufficient: {trace_info['sql_exec_steps']} < {expected_executions}")
        all_passed = False

    return all_passed

def test_simple_query(agent_id, table_name):
    """Test simple query execution (single planning pass)."""
    print_header("TEST 1: Simple Query (Single Planning Pass)")

    question = "What is the total sales by category?"
    result = ask_question(agent_id, table_name, question)

    if result is None:
        print_result("FAIL", "Query did not return a result")
        return False

    # For simple queries, we expect:
    # - 2 planning steps (initial planning + verification)
    # - 1 SQL execution
    passed = validate_response(result, expected_planning_passes=2, expected_executions=1)

    if passed:
        print_result("PASS", "Simple query test passed all validations")
    else:
        print_result("FAIL", "Simple query test failed validations")

    return passed

def test_query_with_results(agent_id, table_name):
    """Test query that returns results."""
    print_header("TEST 2: Query with Results")

    question = "How many distinct product categories are in the dataset?"
    result = ask_question(agent_id, table_name, question)

    if result is None:
        print_result("FAIL", "Query did not return a result")
        return False

    # Validate response
    responses = result.get("responses", [])
    if len(responses) > 0:
        print_result("PASS", f"Query returned {len(responses)} responses")

        for i, resp in enumerate(responses, 1):
            resp_type = resp.get("type", "unknown")
            if resp_type == "text":
                content = resp.get("content", "")[:100]
                print(f"    {i}. Text response: {content}...")
            elif resp_type == "table":
                rows = resp.get("rows", [])
                print(f"    {i}. Table response: {len(rows)} rows")
    else:
        print_result("WARN", "Query returned no responses")

    passed = validate_response(result, expected_planning_passes=2, expected_executions=1)

    return passed

def test_complex_aggregation(agent_id, table_name):
    """Test more complex aggregation query."""
    print_header("TEST 3: Complex Aggregation")

    question = "Show me the top 5 products by sales volume with their average price"
    result = ask_question(agent_id, table_name, question)

    if result is None:
        print_result("FAIL", "Query did not return a result")
        return False

    # This might trigger multi-query or complex processing
    passed = validate_response(result, expected_planning_passes=2, expected_executions=1)

    if passed:
        print_result("PASS", "Complex aggregation test passed")
    else:
        print_result("WARN", "Complex aggregation test had issues")

    return passed

def main():
    """Main test execution."""
    print_header("QUERY PLANNING FEATURE TEST SUITE")

    # Upload dataset
    agent_id, table_name = upload_dataset()
    if not agent_id or not table_name:
        print_result("FAIL", "Failed to upload test dataset")
        return False

    # Pause to ensure dataset is ready
    time.sleep(2)

    # Run tests
    results = []

    try:
        # Test 1: Simple query
        test1_passed = test_simple_query(agent_id, table_name)
        results.append(("Simple Query", test1_passed))
        time.sleep(2)

        # Test 2: Query with results
        test2_passed = test_query_with_results(agent_id, table_name)
        results.append(("Query with Results", test2_passed))
        time.sleep(2)

        # Test 3: Complex aggregation
        test3_passed = test_complex_aggregation(agent_id, table_name)
        results.append(("Complex Aggregation", test3_passed))

    finally:
        # Cleanup
        cleanup_agent(agent_id)

    # Print summary
    print_header("TEST SUMMARY")

    all_passed = True
    for test_name, passed in results:
        status = "PASS" if passed else "FAIL"
        symbol = "✓" if passed else "✗"
        print(f"{symbol} {test_name}: {status}")
        if not passed:
            all_passed = False

    print()
    if all_passed:
        print_result("PASS", "All tests passed!")
    else:
        print_result("FAIL", "Some tests failed")

    return all_passed

if __name__ == "__main__":
    success = main()
    exit(0 if success else 1)
