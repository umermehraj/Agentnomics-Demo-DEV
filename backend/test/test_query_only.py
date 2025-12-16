"""
Query-only test for /api/langgraph/ask endpoint.

This test assumes the 'data_test' table already exists and tests:
1. Simple text query
2. Query execution logging (conversation_id handling)
3. Response structure validation
4. SQL generation and execution
"""

import requests
import json
import time
from datetime import datetime

# Configuration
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

def print_result(status, message, details=None):
    """Print test result."""
    symbol = "✓" if status == "PASS" else "✗" if status == "FAIL" else "⚠"
    print(f"{symbol} [{status}] {message}")
    if details:
        print(f"    {details}")

def test_query_only():
    """Test the ask endpoint with existing data."""
    print_header("QUERY-ONLY ENDPOINT TEST")

    # Test 1: Simple sales query
    print_section("Test 1: Simple sales query")

    test_cases = [
        {
            "name": "Total sales amount",
            "question": "What is the total sales amount?",
            "table_name": "data_test"
        },
        {
            "name": "Sales by store",
            "question": "What is the sales amount for each store?",
            "table_name": "data_test"
        },
        {
            "name": "Average footfall",
            "question": "What is the average footfall per store?",
            "table_name": "data_test"
        }
    ]

    all_passed = True

    for i, test_case in enumerate(test_cases, 1):
        print_section(f"Test Case {i}: {test_case['name']}")

        try:
            payload = {
                "question": test_case["question"],
                "table_name": test_case["table_name"]
            }

            print(f"Question: {test_case['question']}")
            print(f"Table: {test_case['table_name']}")

            start_time = time.time()
            response = requests.post(ASK_ENDPOINT, json=payload, timeout=60)
            elapsed = time.time() - start_time

            print(f"Response Time: {elapsed:.2f}s")
            print(f"Status Code: {response.status_code}")

            if response.status_code != 200:
                print_result("FAIL", f"HTTP {response.status_code}")
                print(f"Response: {response.text[:200]}")
                all_passed = False
                continue

            result = response.json()

            # Validate response structure
            if not isinstance(result, dict):
                print_result("FAIL", "Response is not a JSON object")
                all_passed = False
                continue

            # Check success flag
            if not result.get("success"):
                print_result("FAIL", f"Query failed: {result.get('error')}")
                all_passed = False
                continue

            print_result("PASS", "Query successful")

            # Validate trace
            trace = result.get("trace", [])
            print(f"\n  Execution Trace ({len(trace)} steps):")

            expected_steps = ["query_intake", "sql_generation", "sql_validation", "sql_execution"]
            for step_name in expected_steps:
                step = next((s for s in trace if s.get("step") == step_name), None)
                if step:
                    status = "✓" if step.get("status") != "error" else "✗"
                    duration = step.get("duration_ms", 0)
                    print(f"    {status} {step_name}: {duration}ms")
                    if step.get("error"):
                        print(f"       Error: {step.get('error')}")
                else:
                    print(f"    ✗ {step_name}: NOT FOUND")

            # Validate responses
            responses = result.get("responses", [])
            print(f"\n  Responses ({len(responses)} items):")

            if not responses:
                print_result("WARN", "No responses returned")

            for j, resp in enumerate(responses, 1):
                resp_type = resp.get("type", "unknown")
                print(f"    {j}. Type: {resp_type}")

                if resp_type == "text":
                    content = resp.get("content", "")
                    if content:
                        text_preview = content[:100].replace('\n', ' ')
                        print(f"       Content: {text_preview}...")
                    else:
                        print(f"       Content: [empty]")

                elif resp_type == "table":
                    rows = resp.get("rows", [])
                    headers = resp.get("headers", [])
                    print(f"       Rows: {len(rows)}")
                    print(f"       Columns: {headers}")
                    if rows:
                        print(f"       First row: {rows[0]}")

                elif resp_type == "echart":
                    option = resp.get("option", {})
                    title = resp.get("title", "Unknown")
                    series = option.get("series", [])
                    print(f"       Title: {title}")
                    print(f"       Series: {len(series)}")

            # Validate SQL was generated
            sql = result.get("sql")
            if sql:
                sql_preview = sql[:80].replace('\n', ' ')
                print(f"\n  Generated SQL: {sql_preview}...")
            else:
                print(f"\n  Generated SQL: [not included in response]")

        except requests.exceptions.Timeout:
            print_result("FAIL", "Request timeout")
            all_passed = False
        except requests.exceptions.ConnectionError as e:
            print_result("FAIL", f"Connection error: {str(e)}")
            all_passed = False
        except Exception as e:
            print_result("FAIL", f"Test error: {str(e)}")
            import traceback
            traceback.print_exc()
            all_passed = False

    return all_passed

def test_retry_logic():
    """Test that queries with 0 rows trigger retry logic."""
    print_section("Test: Retry Logic for Empty Results (5 runs)")

    # This query historically returns 0 rows and should trigger retries
    question = "Which store had the highest total sales in the last 12 months?"

    for run_num in range(1, 6):
        print(f"\n  Run {run_num}/5:")

        try:
            payload = {
                "question": question,
                "table_name": "data_test"
            }

            start_time = time.time()
            response = requests.post(ASK_ENDPOINT, json=payload, timeout=90)
            elapsed = time.time() - start_time

            if response.status_code not in [200, 207]:
                print_result("FAIL", f"HTTP {response.status_code}")
                continue

            result = response.json()

            # Check responses
            responses = result.get("responses", [])
            trace = result.get("trace", [])
            error = result.get("error")

            # Look for retries in the trace
            sql_gen_steps = [s for s in trace if s.get("step") == "sql_generation"]
            retry_count = len(sql_gen_steps) - 1  # -1 because first gen is not a retry

            print(f"    Time: {elapsed:.2f}s")
            print(f"    SQL Generations: {len(sql_gen_steps)}")
            print(f"    Retries: {retry_count}")
            print(f"    Success: {result.get('success')}")
            print(f"    Responses: {len(responses)}")
            print(f"    Error: {error}")

            # The key test: did it retry?
            # Retry attempts mean the system tried multiple SQL generations
            if len(sql_gen_steps) > 1:
                print_result("PASS", f"Retry logic triggered ({retry_count} retries)")
            else:
                print_result("WARN", "No retries (query succeeded or failed immediately)")

        except requests.exceptions.Timeout:
            print_result("FAIL", "Request timeout")
        except Exception as e:
            print_result("FAIL", f"Test error: {str(e)}")

def test_database_logging():
    """Test that queries are logged to the database correctly."""
    print_section("Test: Database Logging")

    try:
        import psycopg2
        from dotenv import load_dotenv
        import os

        load_dotenv()

        conn = psycopg2.connect(
            host=os.getenv("DB_HOST"),
            port=os.getenv("DB_PORT"),
            dbname=os.getenv("DB_NAME"),
            user=os.getenv("DB_USER"),
            password=os.getenv("DB_PASSWORD")
        )
        cur = conn.cursor()

        # Get the count of query_executions before
        cur.execute("SELECT COUNT(*) FROM query_executions")
        before_count = cur.fetchone()[0]
        print(f"Executions before test: {before_count}")

        # Run a query
        payload = {
            "question": "How many stores are there?",
            "table_name": "data_test"
        }

        response = requests.post(ASK_ENDPOINT, json=payload, timeout=60)
        result = response.json()

        if not result.get("success"):
            print_result("FAIL", "Query failed before DB check")
            cur.close()
            conn.close()
            return False

        # Allow a moment for the logging to complete
        time.sleep(1)

        # Get the count of query_executions after
        cur.execute("SELECT COUNT(*) FROM query_executions")
        after_count = cur.fetchone()[0]
        print(f"Executions after test: {after_count}")

        if after_count > before_count:
            print_result("PASS", f"Query logged successfully (+{after_count - before_count})")

            # Get the most recent entry
            cur.execute("""
                SELECT id, conversation_id, user_question, sql_attempt_num, rows_returned, error_message
                FROM query_executions
                ORDER BY created_at DESC
                LIMIT 1
            """)

            row = cur.fetchone()
            if row:
                exec_id, conv_id, question, attempt, rows, error = row
                print(f"\n  Latest execution:")
                print(f"    ID: {exec_id}")
                print(f"    Conversation ID: {conv_id}")
                print(f"    Question: {question[:60]}...")
                print(f"    Attempt: {attempt}")
                print(f"    Rows: {rows}")
                print(f"    Error: {error}")
        else:
            print_result("FAIL", "Query not logged to database")
            cur.close()
            conn.close()
            return False

        cur.close()
        conn.close()
        return True

    except ImportError:
        print_result("WARN", "psycopg2 not installed, skipping DB logging test")
        return True
    except Exception as e:
        print_result("FAIL", f"Database test error: {str(e)}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    # Test query execution
    query_success = test_query_only()

    # Test retry logic
    test_retry_logic()

    # Test database logging
    logging_success = test_database_logging()

    # Summary
    print_section("Test Summary")
    print_result("PASS" if query_success else "FAIL", "Query execution tests")
    print_result("PASS" if logging_success else "FAIL", "Database logging test")

    overall_success = query_success and logging_success
    print_section("Overall Result")
    if overall_success:
        print_result("PASS", "All tests passed!")
    else:
        print_result("FAIL", "Some tests failed")

    exit(0 if overall_success else 1)
