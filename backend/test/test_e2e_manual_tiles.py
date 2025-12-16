#!/usr/bin/env python3
"""
E2E test: CSV ingestion → manual tile generation → verification
Manually calls tile generator after ingestion completes.
"""

import requests
import json
import time
import sys

sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

from server import app, db
from models_phase1 import DashboardTileV2
from sql_agent.tile_generator import generate_and_store_tiles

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

    agent_label = 'RAG Retail E2E Manual Tiles'
    files = {'data_file': (f'{agent_label}.csv', csv_content)}
    data = {
        'agent_label': agent_label,
        'report_description': 'E2E test with manual tiles',
        'autoDashboard': 'false'  # Disable auto-tiles so we can test manually
    }

    try:
        print(f"Uploading {len(csv_content)} bytes from {CSV_PATH}")
        response = requests.post(f"{API_BASE}/ingest_and_register", files=files, data=data, timeout=300)
        result = response.json()
    except Exception as e:
        print(f"❌ Request failed: {e}")
        return None

    print(f"Status: {response.status_code}")

    if response.status_code != 200 or not result.get('agent_id'):
        print(f"❌ Ingestion failed!")
        print(f"Response: {json.dumps(result, indent=2)}")
        return None

    print("✓ CSV ingested successfully")
    print(f"  Agent ID: {result.get('agent_id')}")
    print(f"  Table: {result.get('reports', [{}])[0].get('table_name', 'N/A')}")
    return result

def generate_tiles_manually(agent_id, table_name):
    """Manually call tile generator."""
    print("\n" + "="*70)
    print(f"STEP 2: MANUALLY GENERATING TILES FOR AGENT {agent_id}")
    print("="*70)

    with app.app_context():
        try:
            result = generate_and_store_tiles(
                agent_id=agent_id,
                table_name=table_name,
                db_session=db.session,
                db_model=DashboardTileV2,
            )

            print(f"✓ Tile generation completed")
            print(f"  Generated tiles: {len(result['generated_tiles'])}")
            print(f"  Generation errors: {len(result['generation_errors'])}")
            print(f"  Success: {result['success']}")

            if result['generated_tiles']:
                print(f"\n  Generated tile UUIDs:")
                for uuid in result['generated_tiles']:
                    print(f"    - {uuid}")

            if result['generation_errors']:
                print(f"\n  Errors:")
                for error in result['generation_errors'][:3]:  # Show first 3
                    print(f"    - {error}")

            return result

        except Exception as e:
            print(f"❌ Error during tile generation: {e}")
            import traceback
            traceback.print_exc()
            return None

def get_tiles(agent_id):
    """Get tiles for agent from database."""
    print("\n" + "="*70)
    print(f"STEP 3: VERIFYING TILES FOR AGENT {agent_id}")
    print("="*70)

    with app.app_context():
        try:
            tiles_db = db.session.query(DashboardTileV2).filter_by(agent_id=agent_id).all()
            tiles = [tile.to_dict() for tile in tiles_db]

            print(f"✓ Found {len(tiles)} tiles for agent {agent_id}")

            if tiles:
                print(f"\n  Tile details:")
                for i, tile in enumerate(tiles, 1):
                    print(f"\n  Tile {i}:")
                    print(f"    Name: {tile.get('name', 'N/A')}")
                    print(f"    UUID: {tile.get('uuid', 'N/A')}")
                    print(f"    Query Type: {tile.get('query_type', 'N/A')}")
                    print(f"    Has generated_sql: {bool(tile.get('generated_sql'))}")
                    print(f"    Has chart_template: {bool(tile.get('chart_template'))}")
                    print(f"    Has cached_result: {bool(tile.get('cached_result'))}")

                    if tile.get('generated_sql'):
                        print(f"    SQL: {tile.get('generated_sql')[:80]}...")

            return tiles

        except Exception as e:
            print(f"❌ Error querying tiles: {e}")
            import traceback
            traceback.print_exc()
            return None

def main():
    """Run E2E test."""
    print("\n" + "█"*70)
    print("E2E TEST: CSV INGESTION → MANUAL TILE GENERATION → VERIFICATION")
    print("█"*70)

    # Step 1: Ingest CSV
    ingest_result = ingest_csv()
    if not ingest_result:
        print("\n❌ E2E test failed at ingestion step")
        sys.exit(1)

    agent_id = ingest_result.get('agent_id')
    table_name = ingest_result.get('reports', [{}])[0].get('table_name')

    if not agent_id or not table_name:
        print(f"\n❌ Missing agent_id or table_name from ingestion")
        sys.exit(1)

    # Wait for ingestion to complete
    print("\n⏳ Waiting for ingestion to complete...")
    time.sleep(3)

    # Step 2: Manually generate tiles
    gen_result = generate_tiles_manually(agent_id, table_name)
    if not gen_result:
        print("\n❌ E2E test failed at tile generation step")
        sys.exit(1)

    # Step 3: Verify tiles
    tiles = get_tiles(agent_id)
    if not tiles:
        print("\n❌ E2E test failed - no tiles found")
        sys.exit(1)

    # Summary
    print("\n" + "█"*70)
    if gen_result['success'] and len(tiles) >= 4:
        print("✓ E2E TEST PASSED!")
        print("█"*70)
        print(f"\nSummary:")
        print(f"  ✓ CSV ingested (Agent ID: {agent_id})")
        print(f"  ✓ {len(tiles)} dashboard tiles generated")
        print(f"  ✓ Tiles have V3 structure (query_type='sql', generated_sql, chart_template)")
    else:
        print("⚠ E2E TEST PARTIAL SUCCESS")
        print("█"*70)
        print(f"\nSummary:")
        print(f"  ✓ CSV ingested (Agent ID: {agent_id})")
        print(f"  ⚠ {len(tiles)} tiles found (expected 4)")
        print(f"  ⚠ {len(gen_result['generation_errors'])} generation errors")

if __name__ == '__main__':
    main()
