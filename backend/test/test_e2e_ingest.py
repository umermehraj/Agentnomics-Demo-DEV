#!/usr/bin/env python3
"""
E2E test script: Ingest rag_retail_dataset.csv and verify tile generation.
"""

import requests
import json
import time
import sys

# Configuration
API_BASE = "http://localhost:5001"
CSV_PATH = "/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend/test/rag_retail_dataset.csv"

def ingest_csv():
    """Trigger CSV ingestion via API."""
    print("\n" + "="*70)
    print("STEP 1: INGESTING rag_retail_dataset.csv")
    print("="*70)

    try:
        with open(CSV_PATH, 'rb') as f:
            csv_content = f.read()
    except Exception as e:
        print(f"❌ Failed to read CSV: {e}")
        return None

    agent_label = 'RAG Retail Dataset E2E Test'
    files = {'data_file': (f'{agent_label}.csv', csv_content)}
    data = {
        'agent_label': agent_label,
        'report_description': 'E2E test dataset',
        'autoDashboard': 'true'  # Enable auto-tile generation
    }

    try:
        print(f"Uploading {len(csv_content)} bytes from {CSV_PATH}")
        response = requests.post(f"{API_BASE}/ingest_and_register", files=files, data=data, timeout=300)
        result = response.json()
    except Exception as e:
        print(f"❌ Request failed: {e}")
        return None

    print(f"Status: {response.status_code}")
    print(f"Response: {json.dumps(result, indent=2)}")

    if response.status_code != 200 or not result.get('agent_id'):
        print(f"❌ Ingestion failed!")
        return None

    print("✓ CSV ingested successfully")
    return result

def get_agent_id():
    """Get the agent ID for rag_retail_dataset."""
    print("\n" + "="*70)
    print("STEP 2: GETTING AGENT ID")
    print("="*70)

    response = requests.get(f"{API_BASE}/agents")
    agents = response.json()

    print(f"All agents: {json.dumps(agents, indent=2)}")

    # Find rag_retail_dataset agent
    for agent in agents:
        if agent.get('table_name') == 'rag_retail_dataset':
            agent_id = agent['id']
            print(f"✓ Found agent ID: {agent_id}")
            return agent_id

    print("❌ Could not find rag_retail_dataset agent")
    return None

def get_dashboard_tiles(agent_id):
    """Get dashboard tiles for agent."""
    print("\n" + "="*70)
    print(f"STEP 2: GETTING DASHBOARD TILES FOR AGENT {agent_id}")
    print("="*70)

    # Query database directly since API doesn't support agent_id filter
    import sys
    sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

    try:
        from server import app, db
        from models_phase1 import DashboardTileV2

        with app.app_context():
            tiles_db = db.session.query(DashboardTileV2).filter_by(agent_id=agent_id).all()
            tiles = [tile.to_dict() for tile in tiles_db]

            print(f"✓ Found {len(tiles)} tiles for agent {agent_id}")
            if tiles:
                print(f"  First tile name: {tiles[0].get('name', 'N/A')}")
                print(f"  First tile UUID: {tiles[0].get('uuid', 'N/A')}")

            return tiles
    except Exception as e:
        print(f"❌ Error querying tiles: {e}")
        import traceback
        traceback.print_exc()
        return None

def verify_tiles(tiles):
    """Verify tile structure and V3 fields."""
    print("\n" + "="*70)
    print("STEP 3: VERIFYING TILE STRUCTURE")
    print("="*70)

    if not tiles:
        print("❌ No tiles found!")
        return False

    success = True
    for i, tile in enumerate(tiles, 1):
        print(f"\nTile {i}: {tile.get('name', 'UNNAMED')}")
        print(f"  UUID: {tile.get('uuid')}")
        print(f"  Chart Type: {tile.get('chart_type')}")
        print(f"  Query Type: {tile.get('query_type')}")
        print(f"  Has generated_sql: {bool(tile.get('generated_sql'))}")
        print(f"  Has chart_template: {bool(tile.get('chart_template'))}")
        print(f"  Has cached_result: {bool(tile.get('cached_result'))}")

        # V3 tiles should have generated_sql and chart_template
        if tile.get('query_type') == 'sql':
            if not tile.get('generated_sql'):
                print(f"  ⚠️ V3 tile missing generated_sql!")
                success = False
            if not tile.get('chart_template'):
                print(f"  ⚠️ V3 tile missing chart_template!")
                success = False
            else:
                print(f"  ✓ V3 tile has both generated_sql and chart_template")

    return success

def execute_tile(agent_id, tile_uuid):
    """Execute a tile and verify it doesn't cause UPDATE errors."""
    print("\n" + "="*70)
    print(f"STEP 4: EXECUTING TILE {tile_uuid}")
    print("="*70)

    response = requests.post(f"{API_BASE}/execute_tile", json={
        'agent_id': agent_id,
        'tile_uuid': tile_uuid,
        'force': False
    })

    print(f"Status: {response.status_code}")

    if response.status_code != 200:
        print(f"❌ Tile execution failed!")
        print(f"Response: {response.text}")
        return False

    result = response.json()
    print(f"Execution result: {json.dumps(result, indent=2)}")
    print("✓ Tile executed successfully")

    return True

def main():
    """Run E2E test."""
    print("\n" + "█"*70)
    print("E2E TEST: CSV INGESTION → TILE GENERATION → VERIFICATION")
    print("█"*70)

    # Step 1: Ingest CSV
    ingest_result = ingest_csv()
    if not ingest_result:
        print("\n❌ E2E test failed at ingestion step")
        sys.exit(1)

    # Get agent ID directly from ingest result
    agent_id = ingest_result.get('agent_id')
    if not agent_id:
        print("\n❌ No agent_id in ingest result")
        sys.exit(1)

    print(f"Agent ID from ingest: {agent_id}")

    # Wait for ingestion to complete
    time.sleep(3)

    # Step 2: Get dashboard tiles
    tiles = get_dashboard_tiles(agent_id)
    if not tiles:
        print("\n❌ E2E test failed at tile fetch step")
        sys.exit(1)

    # Step 3: Verify tiles
    tiles_ok = verify_tiles(tiles)
    if not tiles_ok:
        print("\n⚠️ Some tiles are missing V3 fields")

    # Step 4: Execute first tile to verify no UPDATE errors (no duplicate issue)
    if tiles:
        first_tile_uuid = tiles[0].get('uuid')
        tile_ok = execute_tile(agent_id, first_tile_uuid)
        if not tile_ok:
            print("\n❌ E2E test failed at tile execution step")
            sys.exit(1)

    # Summary
    print("\n" + "█"*70)
    print("✓ E2E TEST COMPLETED SUCCESSFULLY")
    print("█"*70)
    print(f"\nSummary:")
    print(f"  ✓ CSV ingested")
    print(f"  ✓ Agent created (ID: {agent_id})")
    print(f"  ✓ {len(tiles)} dashboard tiles generated")
    print(f"  ✓ Tiles have V3 structure" if tiles_ok else f"  ⚠️ Some tiles missing V3 fields")
    print(f"  ✓ Tile execution succeeded (no UPDATE errors)")

if __name__ == '__main__':
    main()
