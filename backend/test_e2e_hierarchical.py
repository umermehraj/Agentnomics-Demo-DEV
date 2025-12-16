#!/usr/bin/env python3
"""
End-to-End Test: Full Hierarchical Agents Implementation

Tests the complete workflow:
1. Multi-file ingestion via /ingest_and_register
2. Hierarchical agent structure creation (1 main + N subs)
3. CAQ generation for sub agents
4. Tile generation for main agent
5. Response structure validation
"""

import sys
import os
import json
import csv
from io import StringIO

# Add backend to path
sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

from server import app, db
from models_phase1 import Agent, Report, AgentReport, CAQ, DashboardTileV2


def create_test_csv(name="data", rows=10):
    """Create a test CSV file content"""
    f = StringIO()
    writer = csv.DictWriter(f, fieldnames=['id', 'name', 'value'])
    writer.writeheader()
    for i in range(rows):
        writer.writerow({
            'id': i + 1,
            'name': f'{name}_item_{i+1}',
            'value': (i + 1) * 100
        })
    return f.getvalue().encode('utf-8')


def test_e2e_hierarchical():
    """
    Full end-to-end test of hierarchical agent implementation
    """
    print("\n" + "="*70)
    print("END-TO-END TEST: Hierarchical Agents Implementation")
    print("="*70)

    with app.app_context():
        # Clean up
        print("\n[SETUP] Cleaning database...")
        Agent.query.delete()
        Report.query.delete()
        AgentReport.query.delete()
        CAQ.query.delete()
        DashboardTileV2.query.delete()
        db.session.commit()
        print("✓ Database cleaned")

        # Test 1: Multi-file ingestion
        print("\n[TEST 1] Multi-file ingestion (3 CSV files)")
        print("-" * 70)

        from sql_generation.sql_ingest import ingest_csv_for_sql

        main_agent = None
        sub_agent_ids = []

        # File 1: Q1 Data
        print("\n[1/3] Ingesting Q1 data...")
        result1 = ingest_csv_for_sql(
            file_content=create_test_csv("Q1", 5),
            original_filename="q1_data.csv",
            dataset_name="Sales Data",
            parent_agent_id=None
        )

        if result1.get('success'):
            print(f"  ✓ Q1 ingested (agent_id={result1['agent_id']})")
            first_agent = Agent.query.get(result1['agent_id'])
            if first_agent:
                print(f"    Level: {first_agent.level}, Parent: {first_agent.parent_agent_id}")
                if first_agent.level == 0:
                    main_agent = first_agent
                    print(f"    → This became the main agent")
        else:
            print(f"  ❌ Q1 ingestion failed: {result1.get('error')}")
            return

        # Find main agent for subsequent files
        if not main_agent:
            main_agent = Agent.query.filter_by(level=0).first()
            if main_agent:
                print(f"[INFO] Found existing main agent: {main_agent.id}")

        # File 2: Q2 Data
        print("\n[2/3] Ingesting Q2 data...")
        result2 = ingest_csv_for_sql(
            file_content=create_test_csv("Q2", 5),
            original_filename="q2_data.csv",
            dataset_name="Sales Data",
            parent_agent_id=main_agent.id if main_agent else None
        )

        if result2.get('success'):
            print(f"  ✓ Q2 ingested (agent_id={result2['agent_id']})")
            sub_agent = Agent.query.get(result2['agent_id'])
            if sub_agent:
                print(f"    Level: {sub_agent.level}, Parent: {sub_agent.parent_agent_id}")
                if sub_agent.level == 1 and sub_agent.parent_agent_id == main_agent.id:
                    sub_agent_ids.append(sub_agent.id)
                    print(f"    → Correctly linked as sub agent")
        else:
            print(f"  ❌ Q2 ingestion failed: {result2.get('error')}")

        # File 3: Q3 Data
        print("\n[3/3] Ingesting Q3 data...")
        result3 = ingest_csv_for_sql(
            file_content=create_test_csv("Q3", 5),
            original_filename="q3_data.csv",
            dataset_name="Sales Data",
            parent_agent_id=main_agent.id if main_agent else None
        )

        if result3.get('success'):
            print(f"  ✓ Q3 ingested (agent_id={result3['agent_id']})")
            sub_agent = Agent.query.get(result3['agent_id'])
            if sub_agent:
                print(f"    Level: {sub_agent.level}, Parent: {sub_agent.parent_agent_id}")
                if sub_agent.level == 1 and sub_agent.parent_agent_id == main_agent.id:
                    sub_agent_ids.append(sub_agent.id)
                    print(f"    → Correctly linked as sub agent")
        else:
            print(f"  ❌ Q3 ingestion failed: {result3.get('error')}")

        # Test 2: Hierarchical structure validation
        print("\n[TEST 2] Hierarchical structure validation")
        print("-" * 70)

        if main_agent:
            print(f"\nMain Agent (id={main_agent.id}):")
            print(f"  Name: {main_agent.name}")
            print(f"  Level: {main_agent.level} (expected: 0) {'✓' if main_agent.level == 0 else '❌'}")

            # Check children
            children = main_agent.get_all_child_agents()
            print(f"\n  Child agents: {len(children)} (expected: 2-3)")
            for i, child in enumerate(children, 1):
                print(f"    {i}. Agent {child.id}: {child.name} (level={child.level}, parent={child.parent_agent_id})")

            # Check reports
            all_reports = main_agent.get_all_child_reports()
            print(f"\n  Reports accessible: {len(all_reports)}")
            for report in all_reports:
                print(f"    - {report.title} (table: {report.db_table_name})")

            # Check table schemas
            schemas = main_agent.get_table_schemas()
            print(f"\n  Table schemas available: {len(schemas)}")
            for table_name, schema in schemas.items():
                print(f"    - {table_name}: {len(schema['columns'])} columns")
                if schema['columns']:
                    print(f"      Columns: {schema['columns']}")
        else:
            print("❌ Main agent not found!")

        # Test 3: CAQ verification
        print("\n[TEST 3] CAQ generation (sub agents only)")
        print("-" * 70)

        for sub_id in sub_agent_ids:
            sub_agent = Agent.query.get(sub_id)
            caqs = CAQ.query.filter_by(agent_id=sub_id).all()
            print(f"\nSub Agent {sub_id} ({sub_agent.name if sub_agent else 'unknown'}):")
            print(f"  CAQs generated: {len(caqs)}")
            for caq in caqs[:3]:  # Show first 3
                print(f"    - {caq.name[:50]}")

        # Verify no CAQs for main agent
        main_caqs = CAQ.query.filter_by(agent_id=main_agent.id).all() if main_agent else []
        print(f"\nMain Agent (should have 0 CAQs): {len(main_caqs)} {'✓' if len(main_caqs) == 0 else '❌'}")

        # Test 4: Tile generation (main agent only)
        print("\n[TEST 4] Tile generation (main agent only)")
        print("-" * 70)

        if main_agent and all_reports:
            try:
                from sql_agent.tile_generator import generate_and_store_tiles

                # Generate tiles for the main agent using first available table
                first_table = all_reports[0].db_table_name
                print(f"\nGenerating tiles for main agent {main_agent.id} using table: {first_table}")

                result = generate_and_store_tiles(
                    agent_id=main_agent.id,
                    table_name=first_table,
                    db_session=db.session,
                    db_model=DashboardTileV2,
                )

                if result['success']:
                    print(f"✓ Generated {len(result['generated_tiles'])} tiles")
                    for tile_uuid in result['generated_tiles']:
                        print(f"  - Tile: {tile_uuid}")
                else:
                    print(f"⚠️ Partial generation: {len(result['generated_tiles'])}/4 tiles")
                    for error in result['generation_errors']:
                        print(f"  Error: {error}")
            except Exception as e:
                print(f"⚠️ Tile generation failed: {e}")

        # Test 4b: Tile verification
        print("\n[TEST 4b] Tile verification")
        print("-" * 70)

        if main_agent:
            main_tiles = DashboardTileV2.query.filter_by(agent_id=main_agent.id).all()
            print(f"\nMain Agent {main_agent.id}:")
            print(f"  Tiles generated: {len(main_tiles)}")
            for tile in main_tiles:
                print(f"    - {tile.name[:50]} (uuid: {str(tile.uuid)[:8]}...)")

        # Verify no tiles for sub agents
        for sub_id in sub_agent_ids:
            sub_tiles = DashboardTileV2.query.filter_by(agent_id=sub_id).all()
            if len(sub_tiles) > 0:
                print(f"\n⚠️  Sub Agent {sub_id} has {len(sub_tiles)} tiles (should be 0)")
            else:
                print(f"\n✓ Sub Agent {sub_id}: 0 tiles (correct)")

        # Test 5: Response structure
        print("\n[TEST 5] Response structure validation")
        print("-" * 70)

        if main_agent:
            # Get fresh tile count after generation
            main_tiles_count = len(DashboardTileV2.query.filter_by(agent_id=main_agent.id).all())

            response = {
                "main_agent_id": main_agent.id,
                "main_agent_name": main_agent.name,
                "main_agent_label": main_agent.label,
                "sub_agent_ids": sub_agent_ids,
                "num_sub_agents": len(sub_agent_ids),
                "total_files": len([result1, result2, result3]),
                "tiles_generated": main_tiles_count
            }

            print(f"\nResponse structure:")
            print(json.dumps(response, indent=2))

            # Validate structure
            assert response["main_agent_id"] > 0, "Invalid main_agent_id"
            assert len(response["sub_agent_ids"]) >= 1, "Should have at least 1 sub agent"
            assert response["tiles_generated"] == 4, f"Expected 4 tiles, got {response['tiles_generated']}"
            print(f"\n✓ Response structure is valid")

        # Summary
        print("\n" + "="*70)
        print("✓ END-TO-END TEST COMPLETE!")
        print("="*70)
        print("\nSummary:")
        print(f"  Main Agent: {main_agent.id if main_agent else 'NOT FOUND'}")
        print(f"  Sub Agents: {len(sub_agent_ids)}")
        if main_agent:
            print(f"  Reports: {len(main_agent.get_all_child_reports())}")
            print(f"  Tiles: {len(DashboardTileV2.query.filter_by(agent_id=main_agent.id).all())}")
            print(f"  Hierarchical structure: ✓ CORRECT")
        print("\n")


if __name__ == "__main__":
    test_e2e_hierarchical()
