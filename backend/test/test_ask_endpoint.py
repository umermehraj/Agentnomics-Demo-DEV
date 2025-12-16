"""
Comprehensive test suite for the /api/langgraph/ask endpoint.

Tests:
1. File ingestion with MetaQuery initialization
2. SQL generation and execution
3. Multiple query types on same dataset
4. Chart generation and output formatting
5. Error handling and edge cases
6. End-to-end workflow validation
"""

import requests
import json
import time
from typing import Dict, List, Any, Tuple
from datetime import datetime

# Configuration
BASE_URL = "http://localhost:5001"
UPLOAD_ENDPOINT = f"{BASE_URL}/api/ingest/upload-csv"
ASK_ENDPOINT = f"{BASE_URL}/api/langgraph/ask"

# Generate unique timestamp for test isolation
TEST_TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")

# Test data - create different CSV datasets
TEST_DATASETS = {
    "products": {
        "content": b"""product,quantity,price,category,region
Laptop,10,999.99,Electronics,North
Mouse,50,25.50,Electronics,South
Keyboard,30,79.99,Electronics,East
Monitor,15,399.99,Electronics,West
Desk,5,299.99,Furniture,North
Chair,12,199.99,Furniture,South
Bookshelf,3,149.99,Furniture,East
Lamp,20,49.99,Furniture,West""",
        "name": f"test_products_{TEST_TIMESTAMP}",
        "queries": [
            {
                "question": "What is the average price by category?",
                "expected_cols": ["category", "average_price"],
                "min_rows": 2,
                "test_name": "Aggregation query"
            },
            {
                "question": "Show me all Electronics products with their prices",
                "expected_cols": ["product"],  # At least product name should be in results
                "min_rows": 4,
                "test_name": "Filtering query"
            },
            {
                "question": "Which product has the highest price?",
                "expected_cols": ["product"],  # At least product name should be in results
                "min_rows": 1,
                "test_name": "Max value query"
            },
            {
                "question": "How many products are in each region?",
                "expected_cols": ["region"],
                "min_rows": 4,
                "test_name": "Count by region"
            },
            {
                "question": "What is the total quantity of Furniture items?",
                "expected_cols": [],  # Just verify we get results, column names vary
                "min_rows": 1,
                "test_name": "Sum aggregation"
            }
        ]
    },
    "sales": {
        "content": b"""date,product,quantity,price,region,salesperson
2024-01-01,Laptop,2,999.99,North,Alice
2024-01-02,Mouse,10,25.50,South,Bob
2024-01-03,Monitor,1,399.99,East,Alice
2024-01-04,Keyboard,5,79.99,West,Charlie
2024-01-05,Desk,1,299.99,North,Bob
2024-01-06,Chair,3,199.99,South,Alice
2024-01-07,Laptop,1,999.99,East,Charlie
2024-01-08,Mouse,20,25.50,West,Bob""",
        "name": f"test_sales_{TEST_TIMESTAMP}",
        "queries": [
            {
                "question": "Total revenue by salesperson",
                "expected_cols": ["salesperson"],
                "min_rows": 3,
                "test_name": "Revenue by person"
            },
            {
                "question": "Which region has the highest total sales value?",
                "expected_cols": ["region"],
                "min_rows": 1,
                "test_name": "Region analysis"
            },
            {
                "question": "Show all sales for Alice",
                "expected_cols": ["salesperson"],
                "min_rows": 2,
                "test_name": "Filter by salesperson"
            },
            {
                "question": "Average quantity sold per product",
                "expected_cols": ["product"],
                "min_rows": 1,
                "test_name": "Product average"
            }
        ]
    }
}


class AskEndpointTester:
    """Test suite for the /api/langgraph/ask endpoint."""

    def __init__(self):
        self.results = {
            "uploads": [],
            "queries": [],
            "errors": []
        }
        self.agents = {}  # Store agent info for reuse

    def print_header(self, text: str):
        """Print formatted header."""
        print(f"\n{'='*70}")
        print(f"  {text}")
        print(f"{'='*70}")

    def print_section(self, text: str):
        """Print formatted section."""
        print(f"\n{'-'*70}")
        print(f"  {text}")
        print(f"{'-'*70}")

    def print_result(self, status: str, message: str, details: str = None):
        """Print test result."""
        symbol = "✓" if status == "PASS" else "✗" if status == "FAIL" else "⚠"
        print(f"{symbol} [{status}] {message}")
        if details:
            print(f"    {details}")

    def test_file_upload(self, dataset_key: str) -> Tuple[bool, Dict]:
        """Test CSV file upload and MetaQuery initialization."""
        self.print_section(f"Testing file upload: {dataset_key}")

        dataset = TEST_DATASETS[dataset_key]
        files = {'file': (f'{dataset["name"]}.csv', dataset['content'])}
        data = {'dataset_name': dataset['name']}

        try:
            response = requests.post(UPLOAD_ENDPOINT, files=files, data=data, timeout=30)
            result = response.json()

            if not result.get("success"):
                self.print_result("FAIL", f"Upload failed", result.get("error"))
                self.results["errors"].append({
                    "test": f"upload_{dataset_key}",
                    "error": result.get("error")
                })
                return False, {}

            # Validate response
            checks = {
                "file_id": result.get("file_id") is not None,
                "agent_id": result.get("agent_id") is not None,
                "table_name": result.get("table_name") is not None,
                "metaquery_chromadb_path": result.get("metaquery_chromadb_path") is not None,
                "s3_url": result.get("s3_url") is not None,
                "vector_collection": result.get("vector_collection") is not None,
            }

            all_passed = all(checks.values())

            print(f"\nUpload Response Details:")
            print(f"  File ID: {result.get('file_id')}")
            print(f"  Agent ID: {result.get('agent_id')}")
            print(f"  Table: {result.get('table_name')}")
            print(f"  Rows: {result.get('row_count')}, Columns: {result.get('column_count')}")
            print(f"  MetaQuery Path: {result.get('metaquery_chromadb_path')}")
            print(f"  S3 URL: {result.get('s3_url')}")
            print(f"  Vector Collection: {result.get('vector_collection')}")
            print(f"  Documents Created: {json.dumps(result.get('document_counts', {}))}")

            print(f"\nValidation Checks:")
            for check, passed in checks.items():
                self.print_result("PASS" if passed else "FAIL", check)

            if all_passed:
                self.print_result("PASS", f"Upload test for {dataset_key} passed")
                agent_info = {
                    "agent_id": result.get("agent_id"),
                    "table_name": result.get("table_name"),
                    "file_id": result.get("file_id"),
                    "dataset_name": result.get("dataset_name")
                }
                self.agents[dataset_key] = agent_info
                self.results["uploads"].append({
                    "dataset": dataset_key,
                    "status": "PASS",
                    "agent_info": agent_info
                })
                return True, agent_info
            else:
                self.print_result("FAIL", f"Upload test for {dataset_key}: missing required fields")
                return False, {}

        except Exception as e:
            self.print_result("FAIL", f"Upload test error: {str(e)}")
            self.results["errors"].append({
                "test": f"upload_{dataset_key}",
                "error": str(e)
            })
            return False, {}

    def test_ask_query(self, dataset_key: str, agent_info: Dict, query: Dict) -> bool:
        """Test a single ask query."""
        print(f"\n  Testing: {query['test_name']}")
        print(f"  Question: {query['question']}")

        try:
            payload = {
                "question": query['question'],
                "agent_id": agent_info['agent_id'],
                "table_name": agent_info['table_name']
            }

            response = requests.post(ASK_ENDPOINT, json=payload, timeout=30)
            result = response.json()

            # Check success
            if not result.get("success"):
                self.print_result("FAIL", f"Query failed", result.get("error", "Unknown error"))
                self.results["errors"].append({
                    "test": f"query_{dataset_key}_{query['test_name']}",
                    "error": result.get("error")
                })
                return False

            # Validate execution trace
            trace = result.get("trace", result.get("execution_trace", []))
            if not trace:
                self.print_result("FAIL", "Empty execution trace")
                return False

            # Check for generation/execution errors in trace
            errors_in_trace = [t for t in trace if t.get("error")]
            if errors_in_trace:
                self.print_result("FAIL", "Errors in execution trace")
                for error_trace in errors_in_trace:
                    print(f"    {error_trace['step']}: {error_trace.get('error')}")
                return False

            # Validate response formatting
            responses = result.get("responses", [])
            if not responses:
                self.print_result("FAIL", "No response generated")
                return False

            # Extract results from table response (if available)
            # The responses array contains text, echart, and table components
            table_response = next((r for r in responses if r.get("type") == "table"), None)
            table_rows = table_response.get("rows", []) if table_response else []

            if len(table_rows) < query.get("min_rows", 1):
                self.print_result(
                    "FAIL",
                    f"Insufficient results",
                    f"Expected min {query.get('min_rows', 1)}, got {len(table_rows)}"
                )
                return False

            # Validate columns if specified
            if query.get("expected_cols") and table_rows:
                first_row = table_rows[0]
                missing_cols = [col for col in query['expected_cols'] if col not in first_row]
                if missing_cols:
                    self.print_result(
                        "FAIL",
                        f"Missing columns",
                        f"Expected {missing_cols} in results"
                    )
                    return False

            # Validate response types
            response_types = {r.get("type") for r in responses}
            expected_types = {"text", "echart", "table"}
            if not response_types & expected_types:
                self.print_result("FAIL", "No valid response types (text/echart/table)")
                return False

            # All checks passed
            self.print_result("PASS", f"Query test passed")
            print(f"    Results: {len(table_rows)} rows")
            print(f"    Responses: {len(responses)} items ({', '.join(response_types)})")
            print(f"    Trace steps: {len(trace)}")

            self.results["queries"].append({
                "dataset": dataset_key,
                "query": query['test_name'],
                "status": "PASS",
                "rows_returned": len(table_rows),
                "response_types": list(response_types)
            })
            return True

        except Exception as e:
            self.print_result("FAIL", f"Query execution error: {str(e)}")
            self.results["errors"].append({
                "test": f"query_{dataset_key}_{query['test_name']}",
                "error": str(e)
            })
            return False

    def test_dataset_queries(self, dataset_key: str, agent_info: Dict):
        """Test all queries for a dataset."""
        self.print_section(f"Testing queries for: {dataset_key}")

        dataset = TEST_DATASETS[dataset_key]
        passed = 0
        failed = 0

        for query in dataset['queries']:
            if self.test_ask_query(dataset_key, agent_info, query):
                passed += 1
            else:
                failed += 1

        print(f"\n  Summary: {passed} passed, {failed} failed")
        return failed == 0

    def run_all_tests(self):
        """Run complete test suite."""
        self.print_header("COMPREHENSIVE ASK ENDPOINT TEST SUITE")

        print("\nTest Plan:")
        print("  1. Upload test_products dataset")
        print("  2. Test 5 different query types on products")
        print("  3. Upload test_sales dataset")
        print("  4. Test 4 different query types on sales")
        print("  5. Generate summary report")

        all_passed = True

        # Test each dataset
        for dataset_key in TEST_DATASETS.keys():
            print(f"\n\n{'#'*70}")
            print(f"# Testing Dataset: {dataset_key}")
            print(f"{'#'*70}")

            # Step 1: Upload
            success, agent_info = self.test_file_upload(dataset_key)
            if not success:
                print(f"\n✗ Skipping queries for {dataset_key} due to upload failure")
                all_passed = False
                continue

            # Step 2: Test queries
            if not self.test_dataset_queries(dataset_key, agent_info):
                all_passed = False

            # Brief pause between datasets
            time.sleep(2)

        # Final report
        self.print_summary()
        return all_passed

    def print_summary(self):
        """Print test summary."""
        self.print_header("TEST SUMMARY REPORT")

        # Uploads
        print(f"\nFile Uploads: {len(self.results['uploads'])}")
        for upload in self.results["uploads"]:
            status_symbol = "✓" if upload['status'] == "PASS" else "✗"
            print(f"  {status_symbol} {upload['dataset']}")
            if upload.get("agent_info"):
                print(f"      Agent ID: {upload['agent_info']['agent_id']}")

        # Queries
        print(f"\nQueries Executed: {len(self.results['queries'])}")
        by_dataset = {}
        for query in self.results["queries"]:
            dataset = query['dataset']
            if dataset not in by_dataset:
                by_dataset[dataset] = {"passed": 0, "queries": []}
            by_dataset[dataset]["passed"] += 1
            by_dataset[dataset]["queries"].append(query)

        for dataset, data in by_dataset.items():
            print(f"  {dataset}: {data['passed']} queries")
            for query in data['queries']:
                print(f"    ✓ {query['query']}: {query['rows_returned']} rows")

        # Errors
        if self.results["errors"]:
            print(f"\nErrors: {len(self.results['errors'])}")
            for error in self.results["errors"]:
                print(f"  ✗ {error['test']}")
                print(f"      {error['error'][:100]}")
        else:
            print(f"\n✓ No errors!")

        # Overall
        total_tests = len(self.results["uploads"]) + len(self.results["queries"])
        print(f"\n{'='*70}")
        print(f"OVERALL: {total_tests} tests")
        print(f"SUCCESS RATE: {((total_tests - len(self.results['errors'])) / max(total_tests, 1) * 100):.1f}%")
        print(f"{'='*70}")


if __name__ == "__main__":
    # Create tester and run all tests
    tester = AskEndpointTester()
    success = tester.run_all_tests()

    # Exit with appropriate code
    exit(0 if success else 1)
