#!/usr/bin/env python3
"""Run the test suite with better error diagnostics"""

import subprocess
import sys
import json
import requests
from datetime import datetime

# Start the test in a subprocess and capture output
print("Starting test suite...\n")

result = subprocess.run(
    [sys.executable, 'backend/test/test_query_planning.py'],
    capture_output=True,
    text=True,
    timeout=600
)

print(result.stdout)
if result.stderr:
    print("STDERR:")
    print(result.stderr)

print(f"\nTest exit code: {result.returncode}")

# If tests failed, run a diagnostic query
if result.returncode != 0:
    print("\n" + "="*70)
    print("RUNNING DIAGNOSTIC TEST")
    print("="*70)

    # Upload a fresh dataset
    csv_path = 'backend/test/rag_retail_dataset.csv'
    with open(csv_path, 'rb') as f:
        csv_content = f.read()

    files = {'file': ('diag.csv', csv_content)}
    data = {'dataset_name': f'diag_{datetime.now().strftime("%H%M%S")}'}

    response = requests.post(
        'http://localhost:5001/api/ingest/upload-csv',
        files=files,
        data=data,
        timeout=60
    )

    if response.status_code == 200:
        upload_result = response.json()
        agent_id = upload_result.get('agent_id')
        table_name = upload_result.get('table_name')

        print(f"✓ Uploaded dataset: agent_id={agent_id}, table={table_name}")

        # Try a simple query
        query_response = requests.post(
            'http://localhost:5001/api/langgraph/ask',
            json={
                'question': 'What is the total sales by category?',
                'agent_id': agent_id,
                'table_name': table_name
            },
            timeout=60
        )

        print(f"\nQuery HTTP Status: {query_response.status_code}")

        try:
            query_result = query_response.json()
            print(f"Success field: {query_result.get('success')}")
            print(f"Error field: {query_result.get('error')}")

            if query_result.get('error'):
                print(f"\nError details: {query_result['error']}")

            if query_result.get('success'):
                print(f"\n✓ Diagnostic query succeeded!")
                print(f"Responses: {len(query_result.get('responses', []))} items")
            else:
                print(f"\n✗ Diagnostic query failed")
        except Exception as e:
            print(f"Failed to parse response: {e}")
            print(f"Raw response: {query_response.text[:500]}")

        # Cleanup
        requests.delete(f'http://localhost:5001/api/agents/{agent_id}')
    else:
        print(f"✗ Upload failed: {response.status_code}")
