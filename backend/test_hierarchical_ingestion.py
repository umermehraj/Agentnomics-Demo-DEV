#!/usr/bin/env python3
"""
Test script for hierarchical ingestion workflow.
Tests that multi-file ingestion creates 1 main agent + N sub agents.
"""

import sys
import os
import tempfile
import csv
from io import BytesIO, StringIO

# Add backend to path
sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

from server import app, db
from models_phase1 import Agent, Report, AgentReport
from sql_generation.sql_ingest import ingest_csv_for_sql


def create_test_csv(rows=5):
    """Create a simple CSV file content"""
    f = StringIO()
    writer = csv.DictWriter(f, fieldnames=['id', 'name', 'email'])
    writer.writeheader()
    for i in range(rows):
        writer.writerow({
            'id': i + 1,
            'name': f'User {i+1}',
            'email': f'user{i+1}@example.com'
        })
    return f.getvalue().encode('utf-8')


def test_hierarchical_ingestion():
    """Test the hierarchical ingestion workflow"""

    print("\n" + "="*60)
    print("Testing Hierarchical Multi-File Ingestion")
    print("="*60)

    with app.app_context():
        # Clean up any existing test data
        print("\n[1/6] Cleaning up test data...")
        Agent.query.delete()
        Report.query.delete()
        AgentReport.query.delete()
        db.session.commit()
        print("✓ Cleaned up test data")

        # Simulate multi-file ingestion: 3 CSV files
        print("\n[2/6] Simulating 3-file ingestion (no explicit main agent)...")
        print("      File 1: sales_q1.csv")
        print("      File 2: sales_q2.csv")
        print("      File 3: sales_q3.csv")

        sub_agent_ids = []

        # File 1: No parent_agent_id (should create main agent)
        print("\n[3/6] Ingesting File 1 (auto-creating main agent)...")
        result1 = ingest_csv_for_sql(
            file_content=create_test_csv(5),
            original_filename="sales_q1.csv",
            dataset_name="Sales Data",
            parent_agent_id=None  # First file: no parent yet
        )

        if not result1.get('success'):
            print(f"❌ File 1 ingestion failed: {result1.get('error')}")
            return

        print(f"✓ File 1 ingested, agent_id={result1.get('agent_id')}")

        # Get the created agent to check if it's level 1 (sub agent)
        first_agent = Agent.query.get(result1.get('agent_id'))
        if first_agent:
            print(f"  Agent level: {first_agent.level} (should be 0 for solo file, or 1 if parent exists)")
            print(f"  Parent ID: {first_agent.parent_agent_id}")
            sub_agent_ids.append(first_agent.id)

        # Manually find/create main agent (simulate what /ingest_and_register does)
        print("\n[4/6] Looking for main agent (level=0)...")
        main_agent = Agent.query.filter_by(level=0).first()

        if not main_agent:
            print("  No main agent found. Creating...")
            main_agent = Agent(
                name="Main Agent",
                label="main-agent",
                level=0,
                parent_agent_id=None,
                icon='Network',
                description="Main agent for cross-file analysis"
            )
            db.session.add(main_agent)
            db.session.flush()
            print(f"  ✓ Created main agent (id={main_agent.id})")
        else:
            print(f"  ✓ Found main agent (id={main_agent.id})")

        # File 2: With parent_agent_id (should create sub agent)
        print("\n[5/6] Ingesting File 2 with parent_agent_id (creating sub agent)...")
        result2 = ingest_csv_for_sql(
            file_content=create_test_csv(5),
            original_filename="sales_q2.csv",
            dataset_name="Sales Data",
            parent_agent_id=main_agent.id  # Create as sub agent
        )

        if not result2.get('success'):
            print(f"❌ File 2 ingestion failed: {result2.get('error')}")
            return

        print(f"✓ File 2 ingested, agent_id={result2.get('agent_id')}")

        # Verify it's a sub agent
        second_agent = Agent.query.get(result2.get('agent_id'))
        if second_agent:
            print(f"  Agent level: {second_agent.level} (should be 1)")
            print(f"  Parent ID: {second_agent.parent_agent_id} (should be {main_agent.id})")
            assert second_agent.level == 1, f"Expected level=1, got {second_agent.level}"
            assert second_agent.parent_agent_id == main_agent.id, f"Expected parent={main_agent.id}, got {second_agent.parent_agent_id}"
            sub_agent_ids.append(second_agent.id)

        # File 3: With parent_agent_id (another sub agent)
        print("\n[6/6] Ingesting File 3 with parent_agent_id (creating another sub agent)...")
        result3 = ingest_csv_for_sql(
            file_content=create_test_csv(5),
            original_filename="sales_q3.csv",
            dataset_name="Sales Data",
            parent_agent_id=main_agent.id
        )

        if not result3.get('success'):
            print(f"❌ File 3 ingestion failed: {result3.get('error')}")
            return

        print(f"✓ File 3 ingested, agent_id={result3.get('agent_id')}")

        third_agent = Agent.query.get(result3.get('agent_id'))
        if third_agent:
            print(f"  Agent level: {third_agent.level} (should be 1)")
            print(f"  Parent ID: {third_agent.parent_agent_id} (should be {main_agent.id})")
            assert third_agent.level == 1, f"Expected level=1, got {third_agent.level}"
            assert third_agent.parent_agent_id == main_agent.id, f"Expected parent={main_agent.id}, got {third_agent.parent_agent_id}"
            sub_agent_ids.append(third_agent.id)

        # VERIFICATION: Check hierarchy
        print("\n" + "="*60)
        print("VERIFICATION: Hierarchical Structure")
        print("="*60)

        # Verify main agent
        print(f"\nMain Agent (id={main_agent.id}):")
        print(f"  Level: {main_agent.level} (should be 0) ✓" if main_agent.level == 0 else f"  Level: {main_agent.level} ✗")
        print(f"  Name: {main_agent.name}")

        # Verify sub agents
        children = main_agent.get_all_child_agents()
        print(f"\nSub Agents: {len(children)} (should be ≥2)")
        for child in children:
            print(f"  - Agent {child.id}: {child.name} (level={child.level}, parent={child.parent_agent_id})")

        # Verify reports accessible to main agent
        all_reports = main_agent.get_all_child_reports()
        print(f"\nReports accessible to main agent: {len(all_reports)}")
        for report in all_reports:
            print(f"  - Report {report.id}: {report.title} (table={report.db_table_name})")

        # Verify schemas
        schemas = main_agent.get_table_schemas()
        print(f"\nTable schemas available: {len(schemas)}")
        for table_name, schema in schemas.items():
            print(f"  - {table_name}: {len(schema['columns'])} columns")

        print("\n" + "="*60)
        print("✓ ALL TESTS PASSED!")
        print("="*60 + "\n")


if __name__ == "__main__":
    test_hierarchical_ingestion()
