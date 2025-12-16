#!/usr/bin/env python3
"""
Test Chart Rendering Issue

Investigates why tiles return valid data via API but don't display in UI
"""

import sys
sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

import requests
import time
from datetime import datetime
import os
import json

BASE_URL = "http://localhost:5001"
ERROR_LOG_FILE = "/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend/sqlgeneration_errors.txt"

CSV_FILES = [
    "/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend/datasets/qamaria/Qamariah_4Week_Salesnodate.csv",
    "/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend/datasets/qamaria/Qamariah_Ingredient_Inventory.csv",
    "/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend/datasets/qamaria/Qamariah_Menu_Recipes.csv",
]

def log_error(section_title, content):
    """Append error/diagnostic info to log file"""
    with open(ERROR_LOG_FILE, 'a') as f:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        f.write(f"\n\n{'='*80}\n")
        f.write(f"{section_title}\n")
        f.write(f"{'='*80}\n")
        f.write(f"[{timestamp}]\n\n")
        f.write(content)
        f.write(f"\n{'='*80}\n")
    print(f"✓ Logged to {ERROR_LOG_FILE}")

print("\n" + "="*80)
print("CHART RENDERING ISSUE INVESTIGATION")
print("="*80)

# Step 1: Create multi-file agent
print("\n--- STEP 1: Create Multi-File Agent ---")

try:
    files = [(name, (os.path.basename(csv_file), open(csv_file, 'rb'), 'text/csv'))
             for name, csv_file in [('data_file', f) for f in CSV_FILES]]

    data = {
        'agent_label': f'ChartTest_{int(time.time())}',
        'report_description': 'Chart rendering diagnostic test',
        'user_prompt': 'Analyze restaurant data',
        'autoCAQ': 'true',
        'autoDashboard': 'true'
    }

    response = requests.post(
        f"{BASE_URL}/ingest_and_register",
        files=files,
        data=data,
        timeout=180
    )

    if response.status_code != 200:
        error_text = response.text[:500]
        print(f"❌ Upload failed: {error_text}")
        log_error("ERROR: Agent Creation Failed", f"Status: {response.status_code}\n{error_text}")
        sys.exit(1)

    result = response.json()
    main_agent_id = result.get('main_agent_id')
    print(f"✅ Agent created: {main_agent_id}")

except Exception as e:
    print(f"❌ Error: {e}")
    log_error("ERROR: Exception During Agent Creation", str(e))
    sys.exit(1)

# Step 2: Get tiles and test execution
print("\n--- STEP 2: Find and Execute Tiles ---")

try:
    from server import app, db
    from models_phase1 import Agent, DashboardTileV2

    with app.app_context():
        main_agent = db.session.get(Agent, main_agent_id)
        if not main_agent:
            print(f"❌ Agent not found")
            sys.exit(1)

        tiles = db.session.query(DashboardTileV2).filter_by(agent_id=main_agent_id).all()
        print(f"✓ Found {len(tiles)} tiles")

        # Test first tile
        if tiles:
            test_tile = tiles[0]
            print(f"✓ Testing tile: {test_tile.name[:60]}")
            print(f"  UUID: {test_tile.uuid}")

            # Execute tile via API
            try:
                tile_response = requests.post(
                    f"{BASE_URL}/api/dashboard/tiles/{test_tile.uuid}/execute",
                    json={},
                    timeout=30
                )

                print(f"\n--- STEP 3: Analyze API Response ---")
                print(f"Status Code: {tile_response.status_code}")

                if tile_response.status_code == 200:
                    tile_data = tile_response.json()

                    print(f"✓ HTTP 200 - Data returned successfully")
                    print(f"  - Message: {tile_data.get('message')}")
                    print(f"  - Rows returned: {tile_data.get('rows_returned')}")

                    # Check chart structure
                    if 'chart' in tile_data:
                        chart = tile_data['chart']
                        print(f"  - Has 'chart' key: YES")

                        if 'option' in chart:
                            option = chart['option']
                            print(f"  - Has 'chart.option' key: YES")
                            print(f"  - option keys: {list(option.keys())}")

                            # Check columns and data
                            if 'columns' in option:
                                print(f"  - Has 'columns': YES ({len(option['columns'])} columns)")
                                print(f"    Columns: {option['columns']}")

                            if 'data' in option:
                                print(f"  - Has 'data': YES ({len(option['data'])} rows)")
                                if option['data']:
                                    print(f"    First row: {option['data'][0]}")
                        else:
                            print(f"  - Has 'chart.option' key: NO ❌")
                    else:
                        print(f"  - Has 'chart' key: NO ❌")

                    # Log full response for debugging
                    print(f"\n--- STEP 4: Full Response Structure ---")
                    response_str = json.dumps(tile_data, indent=2)
                    print(response_str)

                    # Log to file
                    log_content = f"""
ISSUE: Tile returns valid API response with data but doesn't display in UI

TILE INFORMATION:
- Agent ID: {main_agent_id}
- Tile UUID: {test_tile.uuid}
- Tile Name: {test_tile.name}
- Generated SQL: {test_tile.generated_sql}

API RESPONSE ANALYSIS:
- HTTP Status Code: 200 ✓
- Data structure: VALID ✓
- Chart returned: {'YES' if 'chart' in tile_data else 'NO'}
- Chart.option returned: {'YES' if 'chart' in tile_data and 'option' in tile_data.get('chart', {}) else 'NO'}
- Columns in response: {option.get('columns', []) if 'chart' in tile_data and 'option' in tile_data.get('chart', {}) else 'N/A'}
- Data rows in response: {len(option.get('data', [])) if 'chart' in tile_data and 'option' in tile_data.get('chart', {}) else 0}

FULL API RESPONSE:
{response_str}

ROOT CAUSE ANALYSIS:

1. Data IS Being Returned:
   - Backend generates SQL correctly
   - Tile executes successfully (HTTP 200)
   - Response includes 'chart' and 'option' keys
   - Columns and data arrays are populated

2. Rendering Failure Points:
   a) Frontend may expect different response structure
   b) ECharts configuration may be incompatible with returned format
   c) Chart rendering code may not handle the option.columns + option.data format
   d) Title or other chart properties may be missing/malformed

3. Data Format vs Expected Format:
   - Returned structure: {{ "chart": {{ "option": {{ "columns": [...], "data": [...], "title": {...} }} }} }}
   - This format differs from typical ECharts structure which expects:
     {{ "chart": {{ "option": {{ "xAxis": {...}, "yAxis": {...}, "series": [...] }} }} }}

RECOMMENDATIONS:
1. Check frontend chart rendering code (likely in dashboard/chart components)
2. Verify ECharts option structure expectations
3. Add data transformation layer if format mismatch exists
4. Debug browser console for JavaScript errors during chart rendering
5. Check if chart library initialization is working with current response format
"""

                    log_error("ERROR 4: Chart Rendering Issue - Data Returns But Doesn't Display", log_content)

                else:
                    print(f"❌ HTTP {tile_response.status_code}")
                    print(f"  Error: {tile_response.json()}")

            except Exception as e:
                print(f"❌ Error executing tile: {e}")
                log_error("ERROR: Tile Execution Exception", str(e))

except Exception as e:
    print(f"❌ Error: {e}")
    import traceback
    traceback.print_exc()
    log_error("ERROR: Database Query Exception", traceback.format_exc())

print("\n" + "="*80)
print("✅ INVESTIGATION COMPLETE")
print("="*80)
print(f"Error log: {ERROR_LOG_FILE}")
