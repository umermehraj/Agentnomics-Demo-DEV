#!/usr/bin/env python3
"""
Test script for hierarchical agent functionality.
Tests Agent model methods for parent-child relationships.
"""

import sys
import os

# Add backend to path
sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

from server import app, db
from models_phase1 import Agent, Report, AgentReport


def test_agent_methods():
    """Test the hierarchical agent methods"""

    print("\n" + "="*60)
    print("Testing Agent Hierarchical Methods")
    print("="*60)

    with app.app_context():
        # Clean up any existing test data
        print("\n[1/5] Cleaning up test data...")
        Agent.query.delete()
        Report.query.delete()
        AgentReport.query.delete()
        db.session.commit()
        print("✓ Cleaned up test data")

        # Create hierarchy: Main Agent > Sub Agent 1 > Sub Agent 2
        print("\n[2/5] Creating agent hierarchy...")
        main_agent = Agent(
            name="Main Agent",
            label="main-agent",
            level=0
        )
        db.session.add(main_agent)
        db.session.flush()

        sub_agent_1 = Agent(
            name="Sub Agent 1",
            label="sub-agent-1",
            level=1,
            parent_agent_id=main_agent.id
        )
        db.session.add(sub_agent_1)
        db.session.flush()

        sub_agent_2 = Agent(
            name="Sub Agent 2",
            label="sub-agent-2",
            level=1,
            parent_agent_id=main_agent.id
        )
        db.session.add(sub_agent_2)
        db.session.flush()

        grandchild_agent = Agent(
            name="Grandchild Agent",
            label="grandchild-agent",
            level=2,
            parent_agent_id=sub_agent_1.id
        )
        db.session.add(grandchild_agent)
        db.session.commit()
        print(f"✓ Created 4 agents: main (id={main_agent.id}), sub1 (id={sub_agent_1.id}), sub2 (id={sub_agent_2.id}), grandchild (id={grandchild_agent.id})")

        # Create reports linked to agents
        print("\n[3/5] Creating reports and linking to agents...")
        report_1 = Report(
            title="Report 1",
            original_filename="report1.csv",
            s3_key="test/report1.csv",
            db_table_name="test_table_1",
            schema_ddl='CREATE TABLE test_table_1 ("id" INTEGER, "name" TEXT)'
        )
        db.session.add(report_1)
        db.session.flush()

        report_2 = Report(
            title="Report 2",
            original_filename="report2.csv",
            s3_key="test/report2.csv",
            db_table_name="test_table_2",
            schema_ddl='CREATE TABLE test_table_2 ("id" INTEGER, "email" TEXT)'
        )
        db.session.add(report_2)
        db.session.flush()

        # Link reports to sub agents
        agent_report_1 = AgentReport(
            agent_id=sub_agent_1.id,
            report_id=report_1.id
        )
        agent_report_2 = AgentReport(
            agent_id=sub_agent_2.id,
            report_id=report_2.id
        )
        db.session.add_all([agent_report_1, agent_report_2])
        db.session.commit()
        print(f"✓ Created 2 reports and linked to sub agents")

        # Test 1: get_all_child_agents()
        print("\n[4/5] Testing get_all_child_agents()...")
        children = main_agent.get_all_child_agents()
        child_ids = [c.id for c in children]
        assert len(children) == 3, f"Expected 3 children, got {len(children)}"
        assert sub_agent_1.id in child_ids, "Sub agent 1 not in children"
        assert sub_agent_2.id in child_ids, "Sub agent 2 not in children"
        assert grandchild_agent.id in child_ids, "Grandchild not in children"
        print(f"✓ Main agent has 3 children: {[c.name for c in children]}")

        # Test 2: get_all_child_reports()
        print("\n[5/5] Testing get_all_child_reports()...")
        reports = main_agent.get_all_child_reports()
        report_ids = [r.id for r in reports]
        assert len(reports) == 2, f"Expected 2 reports, got {len(reports)}"
        assert report_1.id in report_ids, "Report 1 not in reports"
        assert report_2.id in report_ids, "Report 2 not in reports"
        print(f"✓ Main agent sees all {len(reports)} reports from children: {[r.title for r in reports]}")

        # Test 3: Sub agent sees only own reports
        sub_reports = sub_agent_1.get_all_child_reports()
        assert len(sub_reports) == 1, f"Sub agent 1 should see 1 report, got {len(sub_reports)}"
        assert sub_reports[0].id == report_1.id, "Sub agent 1 should see report 1"
        print(f"✓ Sub agent sees only own report: {sub_reports[0].title}")

        # Test 4: _extract_columns()
        columns = Agent._extract_columns(report_1.schema_ddl)
        assert "id" in columns, "Column 'id' not found"
        assert "name" in columns, "Column 'name' not found"
        print(f"✓ _extract_columns() correctly extracted: {columns}")

        # Test 5: _extract_column_types()
        col_types = Agent._extract_column_types(report_1.schema_ddl)
        assert col_types.get("id") == "INTEGER", f"Expected id->INTEGER, got {col_types.get('id')}"
        assert col_types.get("name") == "TEXT", f"Expected name->TEXT, got {col_types.get('name')}"
        print(f"✓ _extract_column_types() correctly extracted: {col_types}")

        # Test 6: get_table_schemas()
        schemas = main_agent.get_table_schemas()
        assert "test_table_1" in schemas, "test_table_1 not in schemas"
        assert "test_table_2" in schemas, "test_table_2 not in schemas"
        assert schemas["test_table_1"]["columns"] == ["id", "name"], "Wrong columns for test_table_1"
        print(f"✓ get_table_schemas() correctly built schemas for {len(schemas)} tables")

    print("\n" + "="*60)
    print("✓ ALL TESTS PASSED!")
    print("="*60 + "\n")


if __name__ == "__main__":
    test_agent_methods()
