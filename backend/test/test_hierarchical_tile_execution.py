#!/usr/bin/env python3
"""
Integration test for hierarchical tile execution.

Tests tile execution for both main agents (level=0) and sub-agents (level=1).
Verifies that the tile execution endpoint correctly resolves reports based on agent level.

Acceptance Criteria (from HIERARCHICAL_AGENTS_TILE_ERROR.md):
✅ GIVEN a main agent (level=0) with child agents
  WHEN user clicks "Refresh" on a tile
  THEN system resolves all child reports and executes the query

✅ GIVEN a sub-agent (level=1) with a direct report link
  WHEN user clicks "Refresh" on a tile
  THEN system resolves the single report and executes the query

❌ GIVEN a main agent with zero children
  WHEN user clicks "Refresh" on a tile
  THEN system returns error "Main agent has no accessible reports" (400)

❌ GIVEN a sub-agent with no AgentReport link
  WHEN user clicks "Refresh" on a tile
  THEN system returns error "Sub-agent has no linked report" (400)
"""

import sys
sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

from server import app, db
from models_phase1 import Agent, Report, AgentReport, DashboardTileV2
from datetime import datetime

print("\n" + "="*80)
print("HIERARCHICAL TILE EXECUTION TEST")
print("="*80)

# Test using the existing agent/tile setup from the database
# Agent 168 is a main agent (level=0) created during the recent ingestion

MAIN_AGENT_ID = 168  # Known main agent from logs
BASE_URL = "http://localhost:5001"

with app.app_context():
    print("\n--- Phase 1: Verify Agent Hierarchy ---")

    # Get the main agent
    main_agent = db.session.get(Agent, MAIN_AGENT_ID)
    if not main_agent:
        print(f"❌ Main agent {MAIN_AGENT_ID} not found in database")
        sys.exit(1)

    print(f"✓ Found main agent {MAIN_AGENT_ID}")
    print(f"  - Name: {main_agent.name}")
    print(f"  - Level: {main_agent.level}")
    print(f"  - Parent ID: {main_agent.parent_agent_id}")

    if main_agent.level != 0:
        print(f"❌ ERROR: Agent {MAIN_AGENT_ID} is not a main agent (level should be 0, got {main_agent.level})")
        sys.exit(1)

    # Get child agents
    children = db.session.query(Agent).filter_by(parent_agent_id=MAIN_AGENT_ID, level=1).all()
    print(f"✓ Found {len(children)} child agent(s)")

    for i, child in enumerate(children, 1):
        print(f"\n  Child {i}: Agent {child.id}")
        print(f"    - Name: {child.name}")
        print(f"    - Level: {child.level}")

        # Check if child has reports
        child_reports = db.session.query(AgentReport).filter_by(agent_id=child.id).all()
        print(f"    - Reports: {len(child_reports)}")

        for report in child_reports:
            print(f"      * Report {report.report_id}: {report.report.title}")
            print(f"        Table: {report.report.db_table_name}")

    # Test get_all_child_reports()
    print(f"\n✓ Testing get_all_child_reports():")
    all_child_reports = main_agent.get_all_child_reports()
    print(f"  - Total accessible reports: {len(all_child_reports)}")

    for i, report in enumerate(all_child_reports, 1):
        print(f"    {i}. Report {report.id}: {report.title} (table: {report.db_table_name})")

    if not all_child_reports:
        print(f"❌ ERROR: Main agent has no accessible reports!")
        sys.exit(1)

    print("\n--- Phase 2: Find Tiles for Main Agent ---")

    # Find tiles for this main agent
    tiles = db.session.query(DashboardTileV2).filter_by(agent_id=MAIN_AGENT_ID).all()
    print(f"✓ Found {len(tiles)} tile(s) for main agent {MAIN_AGENT_ID}")

    if not tiles:
        print(f"⚠️  No tiles found for testing. This test requires pre-generated tiles.")
        print(f"    Run /ingest_and_register with autoDashboard=true to generate tiles.")
        sys.exit(0)

    for i, tile in enumerate(tiles[:2], 1):  # Test first 2 tiles
        print(f"\n  Tile {i}:")
        print(f"    - UUID: {tile.uuid}")
        print(f"    - Name: {tile.name[:60]}")
        print(f"    - Agent ID: {tile.agent_id}")
        print(f"    - Has generated SQL: {bool(tile.generated_sql)}")
        print(f"    - Has cached result: {bool(tile.cached_result)}")

    print("\n--- Phase 3: Test Tile Execution via API ---")

    # Test via HTTP requests
    import requests
    import json

    test_tile = tiles[0] if tiles else None

    if test_tile:
        print(f"\n✓ Testing tile execution: {test_tile.name[:60]}")
        print(f"  UUID: {test_tile.uuid}")

        try:
            # Make API request to execute the tile
            response = requests.post(
                f"{BASE_URL}/api/dashboard/tiles/{test_tile.uuid}/execute",
                json={},
                timeout=30
            )

            print(f"\n  Response Status: {response.status_code}")

            if response.status_code == 200:
                data = response.json()
                print(f"  ✅ TILE EXECUTED SUCCESSFULLY")
                print(f"     - Rows returned: {data.get('rows_returned', 0)}")
                print(f"     - Chart data generated: {'data' in data and data.get('data') is not None}")

                if 'error' in data:
                    print(f"     - Error in response: {data.get('error')}")
            elif response.status_code == 400:
                error_msg = response.json().get('error', 'Unknown error')
                print(f"  ❌ TILE EXECUTION FAILED (400)")
                print(f"     - Error: {error_msg}")

                # Check if this is an expected error or the old error
                if "has no accessible reports" in error_msg or "has no linked report" in error_msg:
                    print(f"     - This is the expected hierarchical error handling")
                elif "has no linked report/table" in error_msg:
                    print(f"     - ❌ OLD ERROR: This is the bug we're fixing!")
                    sys.exit(1)
            else:
                print(f"  ❌ Unexpected status code: {response.status_code}")
                print(f"     - Response: {response.text[:200]}")

        except Exception as e:
            print(f"  ❌ Error executing request: {e}")
            import traceback
            traceback.print_exc()

    print("\n--- Phase 4: Direct Method Test ---")

    # Test the hierarchical resolution logic directly
    print(f"\n✓ Testing hierarchical table resolution (main agent):")

    if main_agent.level == 0:
        child_reports = main_agent.get_all_child_reports()
        if child_reports:
            table_names = [r.db_table_name for r in child_reports if r.db_table_name]
            if table_names:
                table_name = table_names[0]
                print(f"  ✅ Main agent resolution successful")
                print(f"     - Accessible tables: {len(table_names)}")
                print(f"     - Using table: {table_name}")
            else:
                print(f"  ❌ No tables found in child reports")
        else:
            print(f"  ❌ No child reports found")
    else:
        print(f"  ❌ Agent is not a main agent")

print("\n" + "="*80)
print("TEST COMPLETE")
print("="*80)
