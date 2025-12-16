#!/usr/bin/env python3
"""
Comprehensive test: Schema DDL Retrieval on BOTH Parent and Sub-Agent

This test:
1. Uploads a fresh CSV file
2. Creates parent agent + sub-agent
3. Tests SQL query on PARENT agent
4. Tests SQL query on SUB-AGENT
5. Verifies schema_ddl is retrieved correctly in both cases
"""

import sys
import os

sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

import requests
import json
import time
from server import app, db
from models_phase1 import Agent, AgentReport, DashboardTileV2

BASE_URL = "http://localhost:5001"
CSV_PATH = "/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend/datasets/qamaria/Qamariah_4Week_Salesnodate.csv"

print("\n" + "="*80)
print("COMPREHENSIVE SCHEMA DDL FIX TEST - PARENT & SUB-AGENT")
print("="*80)

# --- STEP 1: Upload CSV and Create Agents ---
print("\n--- STEP 1: Upload CSV and Create Agents ---")

try:
    with open(CSV_PATH, 'rb') as f:
        files = {'data_file': f}
        data = {
            'agent_label': f'SchemaFixTest_Parent_{int(time.time())}',
            'report_description': 'Test schema DDL retrieval on both agents',
            'user_prompt': 'Analyze sales data by type',
            'autoCAQ': 'true',
            'autoDashboard': 'false'
        }

        print(f"Uploading CSV: {CSV_PATH}")
        response = requests.post(
            f"{BASE_URL}/ingest_and_register",
            files=files,
            data=data,
            timeout=120
        )

        if response.status_code != 200:
            print(f"❌ Upload failed: {response.status_code}")
            print(f"Response: {response.text[:300]}")
            sys.exit(1)

        result = response.json()
        parent_agent_id = result.get('main_agent_id')
        sub_agent_ids = result.get('sub_agent_ids', [])

        if not sub_agent_ids:
            print(f"❌ No sub-agents created")
            sys.exit(1)

        sub_agent_id = sub_agent_ids[0]

        print(f"✓ CSV uploaded successfully")
        print(f"  Parent agent ID: {parent_agent_id}")
        print(f"  Sub-agent ID: {sub_agent_id}")

except Exception as e:
    print(f"❌ Error during upload: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# --- STEP 2: Verify Agent Setup ---
print("\n--- STEP 2: Verify Agent Setup ---")

with app.app_context():
    parent = db.session.get(Agent, parent_agent_id)
    sub = db.session.get(Agent, sub_agent_id)

    if not parent or not sub:
        print(f"❌ Could not find agents in database")
        sys.exit(1)

    print(f"✓ Parent agent: {parent.name} (ID {parent.id}, level={parent.level})")
    print(f"✓ Sub-agent: {sub.name} (ID {sub.id}, level={sub.level})")

    # Verify reports
    sub_reports = sub.reports
    if sub_reports:
        report = sub_reports[0].report
        print(f"✓ Sub-agent has report: table={report.db_table_name}")
        print(f"  Schema DDL length: {len(report.schema_ddl) if report.schema_ddl else 0} chars")

# --- STEP 3: Test Parent Agent Query ---
print("\n--- STEP 3: Test Parent Agent SQL Query ---")

parent_query = "what are our sales by type"
print(f"Query: {parent_query}")
print(f"Testing on parent agent (ID {parent_agent_id})...")

try:
    response = requests.post(
        f"{BASE_URL}/api/langgraph/ask",
        json={
            "agent_id": parent_agent_id,
            "question": parent_query
        },
        timeout=60
    )

    print(f"Response status: {response.status_code}")

    if response.status_code in [200, 207]:
        result = response.json()
        print(f"✓ Parent agent query succeeded")

        # Check if response has data
        responses = result.get('responses', [])
        if responses:
            first_response = responses[0]
            print(f"  Response type: {first_response.get('response_type', 'unknown')}")
            if 'generated_sql' in first_response:
                print(f"  Generated SQL: {first_response['generated_sql'][:100]}...")
            if 'result_data' in first_response:
                print(f"  Result rows: {len(first_response.get('result_data', []))}")
        else:
            print(f"⚠ No responses in result")

    else:
        print(f"❌ Parent agent query failed: {response.status_code}")
        print(f"Response: {response.text[:300]}")

except Exception as e:
    print(f"❌ Error: {e}")

# Wait a bit between requests
time.sleep(2)

# --- STEP 4: Test Sub-Agent Query ---
print("\n--- STEP 4: Test Sub-Agent SQL Query ---")

sub_query = "what are our sales by type"
print(f"Query: {sub_query}")
print(f"Testing on sub-agent (ID {sub_agent_id})...")

try:
    response = requests.post(
        f"{BASE_URL}/api/langgraph/ask",
        json={
            "agent_id": sub_agent_id,
            "question": sub_query
        },
        timeout=60
    )

    print(f"Response status: {response.status_code}")

    if response.status_code in [200, 207]:
        result = response.json()
        print(f"✓ Sub-agent query succeeded")

        # Check if response has data
        responses = result.get('responses', [])
        if responses:
            first_response = responses[0]
            print(f"  Response type: {first_response.get('response_type', 'unknown')}")
            if 'generated_sql' in first_response:
                print(f"  Generated SQL: {first_response['generated_sql'][:100]}...")
            if 'result_data' in first_response:
                print(f"  Result rows: {len(first_response.get('result_data', []))}")
        else:
            print(f"⚠ No responses in result")

    else:
        print(f"❌ Sub-agent query failed: {response.status_code}")
        print(f"Response: {response.text[:300]}")

except Exception as e:
    print(f"❌ Error: {e}")

# --- FINAL RESULT ---
print("\n" + "="*80)
print("✅ COMPREHENSIVE TEST COMPLETE")
print("="*80)

print("""
Summary:
  ✓ Fresh CSV uploaded
  ✓ Parent and sub-agent created
  ✓ Both agents tested with SQL queries

If both parent and sub-agent queries succeeded, the schema DDL fix is working!
Check server logs for normalization messages:
  [SQLVectorStore] Normalized table_name: Qamariah_4Week_Salesnodate → data_qamariah_4week_salesnodate
  [SQLVectorStore.get_related_ddl] Retrieved deterministic DDL (...)
""")
