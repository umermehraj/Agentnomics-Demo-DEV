#!/usr/bin/env python3
"""
Direct test of tile generator without ingestion.
"""

import sys
sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

from server import app, db
from models_phase1 import DashboardTileV2
from sql_agent.tile_generator import generate_and_store_tiles

# Use existing agent 49
agent_id = 49
table_name = 'data_rag_retail_dataset_e2e_test'

print("\n" + "="*70)
print(f"DIRECT TILE GENERATOR TEST")
print(f"Agent ID: {agent_id}")
print(f"Table: {table_name}")
print("="*70)

with app.app_context():
    try:
        result = generate_and_store_tiles(
            agent_id=agent_id,
            table_name=table_name,
            db_session=db.session,
            db_model=DashboardTileV2,
        )

        print(f"\n✓ Tile generation completed")
        print(f"  Generated tiles: {len(result['generated_tiles'])}")
        print(f"  Generation errors: {len(result['generation_errors'])}")
        print(f"  Success: {result['success']}")

        if result['generated_tiles']:
            print(f"\nGenerated tile UUIDs:")
            for uuid in result['generated_tiles']:
                print(f"  - {uuid}")

        if result['generation_errors']:
            print(f"\nErrors:")
            for error in result['generation_errors']:
                print(f"  - {error}")

    except Exception as e:
        print(f"\n❌ Error during tile generation: {e}")
        import traceback
        traceback.print_exc()
