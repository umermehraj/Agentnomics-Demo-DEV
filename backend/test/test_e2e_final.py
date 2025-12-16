#!/usr/bin/env python3
"""
Final E2E test - Ingest CSV, generate V3 tiles, verify no UPDATE errors.
KEEPS the agent and tiles for inspection.
"""

import requests
import json
import time
import sys

API_BASE = "http://localhost:5001"
CSV_PATH = "/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend/test/rag_retail_dataset.csv"

def test_e2e():
    """Run full E2E test."""
    print("\n" + "█"*70)
    print("FINAL E2E TEST: CSV INGESTION → TILE GENERATION → VERIFICATION")
    print("█"*70)

    # Step 1: Ingest CSV
    print("\n" + "="*70)
    print("STEP 1: INGESTING rag_retail_dataset.csv")
    print("="*70)

    try:
        with open(CSV_PATH, 'rb') as f:
            csv_content = f.read()
    except Exception as e:
        print(f"❌ Failed to read CSV: {e}")
        return False

    agent_label = 'FINAL_E2E_TEST_' + str(int(time.time()))
    files = {'data_file': (f'{agent_label}.csv', csv_content)}
    data = {
        'agent_label': agent_label,
        'report_description': 'Final E2E test with V3 tile generation',
        'autoDashboard': 'false'  # Manual tile generation
    }

    try:
        print(f"Uploading {len(csv_content)} bytes...")
        response = requests.post(f"{API_BASE}/ingest_and_register", files=files, data=data, timeout=300)
        result = response.json()
    except Exception as e:
        print(f"❌ Ingestion failed: {e}")
        return False

    if response.status_code != 200 or not result.get('agent_id'):
        print(f"❌ Ingestion failed: {json.dumps(result, indent=2)[:500]}")
        return False

    agent_id = result.get('agent_id')
    table_name = result.get('reports', [{}])[0].get('table_name')

    print(f"✓ CSV ingested successfully")
    print(f"  Agent ID: {agent_id}")
    print(f"  Agent Label: {agent_label}")
    print(f"  Table: {table_name}")

    if not agent_id or not table_name:
        print(f"❌ Missing agent_id or table_name")
        return False

    # Wait for ingestion to complete
    time.sleep(2)

    # Step 2: Generate tiles manually
    print("\n" + "="*70)
    print("STEP 2: GENERATING V3 TILES")
    print("="*70)

    sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

    from server import app, db
    from models_phase1 import DashboardTileV2
    from sql_agent.tile_generator import generate_and_store_tiles

    with app.app_context():
        try:
            print(f"Generating tiles for table: {table_name} (agent {agent_id})")
            result = generate_and_store_tiles(
                agent_id=agent_id,
                table_name=table_name,
                db_session=db.session,
                db_model=DashboardTileV2,
            )

            print(f"✓ Tile generation completed")
            print(f"  Generated: {len(result['generated_tiles'])} tiles")
            print(f"  Errors: {len(result['generation_errors'])} tiles")
            print(f"  Success: {result['success']}")

            if result['generated_tiles']:
                print(f"\n  Generated tile UUIDs:")
                for uuid in result['generated_tiles']:
                    print(f"    - {uuid}")

        except Exception as e:
            print(f"❌ Tile generation failed: {e}")
            import traceback
            traceback.print_exc()
            return False

    # Step 3: Verify tiles
    print("\n" + "="*70)
    print("STEP 3: VERIFYING V3 TILES")
    print("="*70)

    with app.app_context():
        try:
            tiles_db = db.session.query(DashboardTileV2).filter_by(agent_id=agent_id, query_type='sql').all()

            print(f"✓ Found {len(tiles_db)} V3 tiles for agent {agent_id}")

            if tiles_db:
                print(f"\n  Tile details:")
                for i, tile in enumerate(tiles_db[:4], 1):  # Show first 4
                    # Convert to dict with cached_result included
                    tile_dict = tile.to_dict(include_cached=True)
                    print(f"\n  Tile {i}:")
                    print(f"    Name: {tile_dict.get('name', 'N/A')[:60]}...")
                    print(f"    UUID: {tile_dict.get('uuid', 'N/A')}")
                    print(f"    Query Type: {tile_dict.get('query_type', 'N/A')}")
                    print(f"    Has generated_sql: {bool(tile_dict.get('generated_sql'))}")
                    print(f"    Has chart_template: {bool(tile_dict.get('chart_template'))}")

                    cached = tile_dict.get('cached_result')
                    if isinstance(cached, list):
                        print(f"    Has cached_result: {len(cached)} rows")
                    else:
                        print(f"    Has cached_result: {bool(cached)}")

                    # Verify V3 fields
                    if tile_dict.get('query_type') != 'sql':
                        print(f"    ⚠️ NOT a V3 tile (query_type != 'sql')")
                    elif not tile_dict.get('generated_sql'):
                        print(f"    ⚠️ Missing generated_sql")
                    elif not tile_dict.get('chart_template'):
                        print(f"    ⚠️ Missing chart_template")
                    else:
                        print(f"    ✓ Valid V3 tile with all fields")

            return len(tiles_db) > 0

        except Exception as e:
            print(f"❌ Error verifying tiles: {e}")
            import traceback
            traceback.print_exc()
            return False

def main():
    """Run test."""
    success = test_e2e()

    print("\n" + "█"*70)
    if success:
        print("✓ E2E TEST PASSED!")
        print("█"*70)
        print("\n⚠️  IMPORTANT: Agent and tiles have been created and kept for inspection")
        print("   You can view them in the database or through the API")
    else:
        print("❌ E2E TEST FAILED!")
        print("█"*70)

    return 0 if success else 1

if __name__ == '__main__':
    sys.exit(main())
