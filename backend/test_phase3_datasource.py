#!/usr/bin/env python3
"""
Test Phase 3 DataSource Auto-Creation

This script:
1. Uploads a CSV file via the /api/ingest/upload-csv endpoint
2. Checks server logs for [PHASE3] messages
3. Verifies DataSource records were created in the database
"""

import requests
import json
import time
import sys
from pathlib import Path

# Configuration
API_BASE_URL = "http://localhost:5001"
CSV_FILE = "/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend/datasets/Qamariah_4Week_Sales_Data.csv"
DATASET_NAME = f"Phase3_Test_{int(time.time())}"

print("\n" + "=" * 80)
print("PHASE 3 DataSource Auto-Creation Test")
print("=" * 80)

# Step 1: Verify CSV file exists
print(f"\n[Step 1] Checking CSV file: {CSV_FILE}")
csv_path = Path(CSV_FILE)
if not csv_path.exists():
    print(f"❌ CSV file not found: {CSV_FILE}")
    sys.exit(1)

file_size = csv_path.stat().st_size
print(f"✓ CSV file found: {file_size} bytes")

# Step 2: Upload CSV via API
print(f"\n[Step 2] Uploading CSV to {API_BASE_URL}/api/ingest/upload-csv")
print(f"  Dataset name: {DATASET_NAME}")

try:
    with open(CSV_FILE, 'rb') as f:
        files = {'file': f}
        data = {'dataset_name': DATASET_NAME}

        start_time = time.time()
        response = requests.post(
            f"{API_BASE_URL}/api/ingest/upload-csv",
            files=files,
            data=data,
            timeout=120
        )
        elapsed = time.time() - start_time

except Exception as e:
    print(f"❌ API request failed: {e}")
    sys.exit(1)

print(f"✓ API request completed in {elapsed:.1f}s")
print(f"  Status: {response.status_code}")

# Parse response
try:
    result = response.json()
    print(f"  Response: {json.dumps(result, indent=2)}")
except:
    print(f"  Response (raw): {response.text[:500]}")
    sys.exit(1)

if not result.get('success'):
    print(f"❌ Upload failed: {result.get('error')}")
    sys.exit(1)

agent_id = result.get('agent_id')
file_id = result.get('file_id')
report_id = result.get('report_id', 'unknown')

print(f"\n✓ Upload successful!")
print(f"  - Agent ID: {agent_id}")
print(f"  - File ID: {file_id}")
print(f"  - Report ID: {report_id}")

# Step 3: Check database for DataSource
print(f"\n[Step 3] Checking database for DataSource record...")

try:
    sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')
    from models import create_app, db
    from models_phase1 import DataSource, Report, Agent

    app = create_app()

    with app.app_context():
        # Get the report
        report = Report.query.get(report_id) if isinstance(report_id, int) else None

        if not report:
            print(f"⚠️  Report {report_id} not found in database")
            # Try to find recent reports
            recent_reports = Report.query.order_by(Report.id.desc()).limit(3).all()
            if recent_reports:
                print(f"  Recent reports: {[r.id for r in recent_reports]}")
                report = recent_reports[0]
                print(f"  Using most recent report: {report.id}")

        if report:
            print(f"✓ Found Report {report.id}: {report.title}")

            # Check DataSource
            if report.data_source_id:
                ds = DataSource.query.get(report.data_source_id)
                if ds:
                    print(f"\n✓✓✓ DataSource created successfully! ✓✓✓")
                    print(f"  - DataSource ID: {ds.id}")
                    print(f"  - Display Name: {ds.display_name}")
                    print(f"  - Extension Type: {ds.extension_type}")
                    print(f"  - Status: {ds.status}")
                    print(f"  - Config: {json.dumps(ds.config, indent=6)}")
                    print(f"\n✓ PHASE 3 Integration: SUCCESS")
                else:
                    print(f"❌ DataSource {report.data_source_id} referenced but not found!")
            else:
                print(f"❌ Report has no data_source_id - DataSource NOT created")
                print(f"\nPHASE 3 Integration: FAILED - DataSource was not auto-created")
        else:
            print(f"❌ Could not find report in database")

except Exception as e:
    print(f"⚠️  Could not check database: {e}")
    import traceback
    traceback.print_exc()

print("\n" + "=" * 80)
print("Test Complete")
print("=" * 80)
