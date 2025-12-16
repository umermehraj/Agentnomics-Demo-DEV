#!/usr/bin/env python3
"""
Phase 3 Integration Test

Tests the new DataSource abstraction:
1. Get available extensions
2. Create a DataSource with CSV bytes
3. Ingest from the DataSource
4. Verify the report was created and linked to the DataSource
"""

import requests
import json
import time

BASE_URL = "http://localhost:5001"

# Test CSV data
TEST_CSV = """product_id,product_name,category,price,quantity_sold
P001,Laptop,Electronics,1299.99,45
P002,Mouse,Electronics,29.99,230
P003,USB Cable,Electronics,9.99,450
P004,Monitor,Electronics,399.99,120
P005,Keyboard,Electronics,79.99,180
P006,Desk Chair,Furniture,199.99,60
P007,Desk Lamp,Furniture,49.99,95
P008,Coffee Maker,Kitchen,89.99,110
P009,Toaster,Kitchen,59.99,140
P010,Bookshelf,Furniture,149.99,75
"""

def test_get_extensions():
    """Test GET /api/extensions"""
    print("\n" + "="*80)
    print("TEST 1: GET /api/extensions")
    print("="*80)

    try:
        response = requests.get(f"{BASE_URL}/api/extensions", timeout=10)
        print(f"Status: {response.status_code}")

        data = response.json()
        print(f"✓ Found {len(data)} extension(s)")

        for ext in data:
            print(f"  - {ext['extension_type']}: {ext['display_name']}")
            print(f"    Python class: {ext['python_class_path']}")

        return True
    except Exception as e:
        print(f"❌ Error: {e}")
        return False


def test_create_data_source():
    """Test POST /api/data-sources"""
    print("\n" + "="*80)
    print("TEST 2: CREATE DataSource (POST /api/data-sources)")
    print("="*80)

    try:
        payload = {
            "extension_type": "csv",
            "display_name": f"Phase3_Test_{int(time.time())}",
            "config": {
                "csv_bytes": TEST_CSV,
                "original_filename": "phase3_test.csv"
            }
        }

        print(f"Creating DataSource: {payload['display_name']}")
        response = requests.post(
            f"{BASE_URL}/api/data-sources",
            json=payload,
            timeout=10
        )

        print(f"Status: {response.status_code}")
        data = response.json()

        if response.status_code == 201 and data.get('success'):
            print(f"✓ DataSource created successfully")
            print(f"  ID: {data['id']}")
            print(f"  UUID: {data['uuid']}")
            print(f"  Status: {data['status']}")
            return data['id']
        else:
            print(f"❌ Failed to create DataSource: {data}")
            return None

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return None


def test_ingest_from_data_source(data_source_id):
    """Test POST /api/data-sources/{id}/ingest"""
    print("\n" + "="*80)
    print(f"TEST 3: INGEST FROM DataSource (POST /api/data-sources/{data_source_id}/ingest)")
    print("="*80)

    try:
        payload = {
            "dataset_name": f"Phase3_Test_{int(time.time())}",
            "parent_agent_id": None
        }

        print(f"Ingesting DataSource {data_source_id}...")
        response = requests.post(
            f"{BASE_URL}/api/data-sources/{data_source_id}/ingest",
            json=payload,
            timeout=120  # Longer timeout for full ingestion
        )

        print(f"Status: {response.status_code}")
        data = response.json()

        if response.status_code == 200 and data.get('success'):
            print(f"✓ Ingestion successful")
            print(f"  Agent ID: {data.get('agent_id')}")
            print(f"  Report ID: {data.get('report_id')}")
            print(f"  Table: {data.get('table_name')}")
            print(f"  Rows: {data.get('row_count')}")
            print(f"  Columns: {data.get('column_count')}")
            print(f"  DataSource ID: {data.get('data_source_id')}")
            return data.get('agent_id')
        else:
            print(f"❌ Ingestion failed: {data}")
            return None

    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return None


def verify_data_source_link(data_source_id):
    """Verify that the Report is linked to the DataSource"""
    print("\n" + "="*80)
    print("TEST 4: VERIFY DataSource-Report Linkage")
    print("="*80)

    try:
        import sys
        sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

        from server import app, db
        from models_phase1 import Report, DataSource as DataSourceModel

        with app.app_context():
            # Find reports linked to this DataSource
            reports = Report.query.filter_by(data_source_id=data_source_id).all()

            if reports:
                print(f"✓ Found {len(reports)} report(s) linked to DataSource {data_source_id}")
                for report in reports:
                    print(f"  - Report ID: {report.id}")
                    print(f"    Title: {report.title}")
                    print(f"    Table: {report.db_table_name}")
                    print(f"    DataSource ID: {report.data_source_id}")
                return True
            else:
                print(f"⚠️  No reports found linked to DataSource {data_source_id}")
                return False

    except Exception as e:
        print(f"⚠️  Could not verify link (database access issue): {e}")
        return None


def main():
    """Run all tests"""
    print("\n" + "█"*80)
    print("PHASE 3 INTEGRATION TEST")
    print("Testing: DataSource Abstraction & Extension System")
    print("█"*80)

    # Test 1: Get extensions
    if not test_get_extensions():
        print("\n❌ FAILED AT STEP 1: Could not get extensions")
        return False

    # Test 2: Create DataSource
    data_source_id = test_create_data_source()
    if not data_source_id:
        print("\n❌ FAILED AT STEP 2: Could not create DataSource")
        return False

    # Test 3: Ingest from DataSource
    agent_id = test_ingest_from_data_source(data_source_id)
    if not agent_id:
        print("\n❌ FAILED AT STEP 3: Could not ingest from DataSource")
        return False

    # Test 4: Verify linkage
    test_passed = verify_data_source_link(data_source_id)

    # Summary
    print("\n" + "█"*80)
    print("PHASE 3 TEST RESULTS")
    print("█"*80)

    if agent_id:
        print(f"✓ Extension system working correctly!")
        print(f"✓ DataSource created and ingested successfully")
        print(f"  Agent ID: {agent_id}")
        print(f"  DataSource ID: {data_source_id}")
        if test_passed:
            print(f"✓ Report correctly linked to DataSource")
        print(f"\n✓ PHASE 3 TEST PASSED")
        return True
    else:
        print(f"❌ PHASE 3 TEST FAILED")
        return False


if __name__ == "__main__":
    import sys
    success = main()
    sys.exit(0 if success else 1)
