"""
Detailed analysis test for retry logic with sample data injection.

This test runs the problematic query multiple times and analyzes:
1. SQL generation attempts and their content
2. Retry logic triggering
3. Whether sample data is being used effectively
"""

import requests
import json
import time

BASE_URL = "http://localhost:5001"
ASK_ENDPOINT = f"{BASE_URL}/api/langgraph/ask"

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

def analyze_single_run(run_num):
    """Analyze a single run of the problematic query."""
    print_section(f"Run {run_num}: Detailed Analysis")

    payload = {
        "question": "Which store had the highest total sales in the last 12 months?",
        "table_name": "data_test"
    }

    try:
        start_time = time.time()
        response = requests.post(ASK_ENDPOINT, json=payload, timeout=90)
        elapsed = time.time() - start_time

        if response.status_code not in [200, 207]:
            print(f"✗ HTTP {response.status_code}")
            return False

        result = response.json()
        trace = result.get("trace", [])

        # Extract SQL generation steps
        sql_steps = [s for s in trace if s.get("step") == "sql_generation"]
        print(f"\nSQL Generation Attempts: {len(sql_steps)}")

        for i, step in enumerate(sql_steps, 1):
            print(f"\n  Attempt {i}:")
            print(f"    Status: {step.get('status')}")
            print(f"    Duration: {step.get('duration_ms')}ms")

            # Try to extract SQL from output
            if step.get("output"):
                output = step.get("output")
                if isinstance(output, str):
                    try:
                        output_data = json.loads(output)
                        if "sql" in output_data:
                            sql = output_data["sql"]
                            # Print first 120 chars of SQL
                            sql_preview = sql[:120].replace("\n", " ")
                            print(f"    SQL: {sql_preview}...")
                    except json.JSONDecodeError:
                        pass

            if step.get("error"):
                print(f"    Error: {step.get('error')}")

        # Extract execution steps
        exec_steps = [s for s in trace if s.get("step") == "sql_execution"]
        print(f"\nSQL Execution Attempts: {len(exec_steps)}")

        for i, step in enumerate(exec_steps, 1):
            print(f"\n  Attempt {i}:")
            print(f"    Status: {step.get('status')}")

            if step.get("output"):
                output = step.get("output")
                if isinstance(output, str):
                    try:
                        output_data = json.loads(output)
                        rows = output_data.get("rows_returned", "unknown")
                        print(f"    Rows Returned: {rows}")
                        if output_data.get("error"):
                            error_msg = output_data.get("error")[:100]
                            print(f"    Error: {error_msg}")
                    except json.JSONDecodeError:
                        pass

            if step.get("error"):
                print(f"    Error: {step.get('error')}")

        # Summary
        print(f"\nSummary:")
        print(f"  Total Time: {elapsed:.2f}s")
        print(f"  Final Success: {result.get('success')}")
        print(f"  Final Error: {result.get('error')}")
        print(f"  Responses: {len(result.get('responses', []))} items")

        return result.get("success", False)

    except requests.exceptions.Timeout:
        print("✗ Request timeout")
        return False
    except Exception as e:
        print(f"✗ Test error: {str(e)}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Run analysis test suite."""
    print_header("RETRY LOGIC WITH SAMPLE DATA - DETAILED ANALYSIS")

    success_count = 0
    total_runs = 5

    for run_num in range(1, total_runs + 1):
        success = analyze_single_run(run_num)
        if success:
            success_count += 1

    print_header("ANALYSIS SUMMARY")
    print(f"\nTotal Runs: {total_runs}")
    print(f"Successful: {success_count}")
    print(f"Failed: {total_runs - success_count}")
    print(f"Success Rate: {(success_count / total_runs) * 100:.1f}%")

    if success_count >= 3:
        print("\n✓ [PASS] Retry logic showing good improvement")
    elif success_count >= 1:
        print("\n⚠ [WARN] Retry logic helping but inconsistent")
    else:
        print("\n✗ [FAIL] Retry logic not effective")


if __name__ == "__main__":
    main()
