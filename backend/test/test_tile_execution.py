#!/usr/bin/env python3
"""
Test tile execution - verify no duplicate UPDATE errors.
"""

import sys
sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

from server import app, db
from models_phase1 import DashboardTileV2
from uuid import UUID

print("\n" + "="*70)
print("TILE EXECUTION TEST - Testing for UPDATE duplicate errors")
print("="*70)

agent_id = 57
tile_uuids = [
    'f2c30478-94ed-498a-ae42-2d2a581d59a0',  # Will search for V3 tiles from recent runs
]

with app.app_context():
    # Find V3 tiles from agent 57
    tiles = db.session.query(DashboardTileV2).filter_by(
        agent_id=agent_id,
        query_type='sql'
    ).all()

    print(f"\n✓ Found {len(tiles)} V3 tiles for agent {agent_id}")

    for i, tile in enumerate(tiles, 1):
        print(f"\n{'='*70}")
        print(f"Tile {i}: {tile.name[:60]}...")
        print(f"  UUID: {tile.uuid}")
        print(f"  Query Type: {tile.query_type}")
        print(f"  Generated SQL: {tile.generated_sql[:100] if tile.generated_sql else 'None'}...")
        print(f"  Has cached_result: {bool(tile.cached_result)}")

        try:
            # Simulate executing a tile (just update the last_executed field)
            from datetime import datetime
            tile.last_executed = datetime.utcnow()
            db.session.flush()  # Flush first to detect any issues

            # Now commit
            db.session.commit()

            print(f"  ✓ Tile execution update succeeded (no duplicate error)")

        except Exception as e:
            error_str = str(e)
            if "expected to update 1 row" in error_str and "were matched" in error_str:
                print(f"  ❌ DUPLICATE UPDATE ERROR DETECTED:")
                print(f"     {error_str[:200]}...")
            else:
                print(f"  ❌ Other error occurred:")
                print(f"     {error_str[:200]}...")

            # Rollback for next iteration
            db.session.rollback()

print("\n" + "="*70)
print("TEST COMPLETE")
print("="*70)
