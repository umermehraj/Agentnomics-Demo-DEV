#!/usr/bin/env python3
"""
Multi-File Agent Creation Test with SQL Error Logging

Creates an agent with 3 CSV files:
1. Qamariah_4Week_Salesnodate.csv
2. Qamariah_Ingredient_Inventory.csv
3. Qamariah_Menu_Recipes.csv

Logs any SQL generation errors to sqlgeneration_errors.txt
"""

import sys
sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

import requests
import time
from datetime import datetime
import os

BASE_URL = "http://localhost:5001"
ERROR_LOG_FILE = "/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend/sqlgeneration_errors.txt"

CSV_FILES = [
    "/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend/datasets/qamaria/Qamariah_4Week_Salesnodate.csv",
    "/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend/datasets/qamaria/Qamariah_Ingredient_Inventory.csv",
    "/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend/datasets/qamaria/Qamariah_Menu_Recipes.csv",
]

def log_error(error_msg):
    """Append error to log file without overwriting"""
    with open(ERROR_LOG_FILE, 'a') as f:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        f.write(f"\n[{timestamp}] {error_msg}\n")
    print(f"✓ Logged error to {ERROR_LOG_FILE}")

print("\n" + "="*80)
print("MULTI-FILE AGENT CREATION TEST")
print("="*80)

# Verify CSV files exist
print("\n--- Verifying CSV Files ---")
for csv_file in CSV_FILES:
    if os.path.exists(csv_file):
        size = os.path.getsize(csv_file)
        print(f"✓ {os.path.basename(csv_file)} ({size} bytes)")
    else:
        print(f"❌ {csv_file} NOT FOUND")
        sys.exit(1)

# Create agent with 3 files
print("\n--- Creating Multi-File Agent ---")

try:
    files = []
    for csv_file in CSV_FILES:
        with open(csv_file, 'rb') as f:
            files.append(('data_file', (os.path.basename(csv_file), f, 'text/csv')))

    data = {
        'agent_label': f'Qamaria_MultiFile_{int(time.time())}',
        'report_description': 'Multi-file agent with sales, inventory, and recipes',
        'user_prompt': 'Analyze comprehensive restaurant data',
        'autoCAQ': 'true',
        'autoDashboard': 'true'
    }

    print(f"Agent label: {data['agent_label']}")
    print(f"Files to upload: {len(CSV_FILES)}")

    response = requests.post(
        f"{BASE_URL}/ingest_and_register",
        files=[(name, (os.path.basename(csv_file), open(csv_file, 'rb'), 'text/csv'))
               for name, csv_file in [('data_file', f) for f in CSV_FILES]],
        data=data,
        timeout=180
    )

    print(f"Response status: {response.status_code}")

    if response.status_code != 200:
        error_text = response.text[:500]
        print(f"❌ Upload failed: {error_text}")
        log_error(f"Upload failed with status {response.status_code}: {error_text}")
        sys.exit(1)

    result = response.json()
    main_agent_id = result.get('main_agent_id')
    sub_agent_ids = result.get('sub_agent_ids', [])

    print(f"✅ Upload successful")
    print(f"   - Main agent ID: {main_agent_id}")
    print(f"   - Sub-agents created: {len(sub_agent_ids)}")

    # Log success
    with open(ERROR_LOG_FILE, 'a') as f:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        f.write(f"\n[{timestamp}] SUCCESS: Created multi-file agent {main_agent_id} with {len(sub_agent_ids)} sub-agents\n")

    # Get tiles and test execution
    from server import app, db
    from models_phase1 import Agent, DashboardTileV2

    with app.app_context():
        main_agent = db.session.get(Agent, main_agent_id)
        if main_agent:
            print(f"\n--- Agent Verification ---")
            print(f"✓ Main agent: {main_agent.name} (level={main_agent.level})")

            children = [c for c in main_agent.children]
            print(f"✓ Child agents: {len(children)}")

            all_reports = main_agent.get_all_child_reports()
            print(f"✓ Child reports: {len(all_reports)}")

            for report in all_reports:
                print(f"  - {report.title} (table: {report.db_table_name})")

            # Test tile execution
            tiles = db.session.query(DashboardTileV2).filter_by(agent_id=main_agent_id).all()
            print(f"\n--- Tile Testing ---")
            print(f"✓ Tiles created: {len(tiles)}")

            if tiles:
                test_tile = tiles[0]
                print(f"✓ Testing tile: {test_tile.name[:60]}")

                tile_response = requests.post(
                    f"{BASE_URL}/api/dashboard/tiles/{test_tile.uuid}/execute",
                    json={},
                    timeout=30
                )

                if tile_response.status_code == 200:
                    print(f"✅ Tile executed successfully (HTTP 200)")
                    tile_data = tile_response.json()
                    print(f"   - Message: {tile_data.get('message', 'N/A')}")
                elif tile_response.status_code == 400:
                    error_msg = tile_response.json().get('error', 'Unknown error')
                    print(f"❌ Tile execution failed: {error_msg}")
                    log_error(f"Tile execution failed for agent {main_agent_id}: {error_msg}")

except Exception as e:
    error_msg = str(e)
    print(f"❌ Error: {error_msg}")
    import traceback
    traceback.print_exc()
    log_error(f"Exception during multi-file agent creation: {error_msg}\n{traceback.format_exc()}")
    sys.exit(1)

print("\n" + "="*80)
print("✅ TEST COMPLETE")
print("="*80)
print(f"Error log file: {ERROR_LOG_FILE}")
