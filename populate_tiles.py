#!/usr/bin/env python3
"""
Database Tile Population Script

This script populates the database with dashboard tiles from CSV files located in
frontend/public/dashboards/. It uses the existing migration infrastructure.

Usage:
    python populate_tiles.py

The script will:
1. Read all CSV files from frontend/public/dashboards/
2. Parse the tile information (UUID, Name, Description, Variables, Query)
3. Populate the dashboard_tiles table in the database
4. Provide feedback on the population process
"""

import os
import sys
from pathlib import Path

# Add the backend directory to the Python path
backend_dir = Path(__file__).parent / 'backend'
sys.path.insert(0, str(backend_dir))
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Import the existing migration functions
from backend.migrate_data import migrate_dashboard_tiles, create_app
from backend.models import db, DashboardTile

def check_existing_tiles():
    """Check if tiles already exist in the database."""
    app = create_app()
    with app.app_context():
        existing_count = db.session.query(DashboardTile).count()
        return existing_count

def list_dashboard_files():
    """List all dashboard CSV files that will be processed."""
    dashboards_dir = project_root / 'frontend' / 'public' / 'dashboards'
    csv_files = list(dashboards_dir.glob('*.csv'))
    return csv_files

def populate_database_tiles():
    """Main function to populate database with tiles."""
    print("🎯 Dashboard Tile Database Population Script")
    print("=" * 50)

    # Check current state
    existing_count = check_existing_tiles()
    csv_files = list_dashboard_files()

    print(f"📊 Current tiles in database: {existing_count}")
    print(f"📁 CSV files found: {len(csv_files)}")

    if csv_files:
        print("\n📄 Files to be processed:")
        for csv_file in csv_files:
            print(f"  • {csv_file.name}")
    else:
        print("❌ No CSV files found in frontend/public/dashboards/")
        return False

    if existing_count > 0:
        response = input(f"\n⚠️  Database already contains {existing_count} tiles. Replace them? (y/N): ")
        if response.lower() != 'y':
            print("✋ Operation cancelled.")
            return False

    print("\n🚀 Starting tile population...")

    # Use the existing migration function
    success = migrate_dashboard_tiles()

    if success:
        # Show final count
        final_count = check_existing_tiles()
        print(f"\n🎉 Successfully populated database with {final_count} tiles!")

        # Show summary by agent type
        app = create_app()
        with app.app_context():
            agent_counts = db.session.query(
                DashboardTile.agent_label,
                db.func.count(DashboardTile.id)
            ).group_by(DashboardTile.agent_label).all()

            print("\n📈 Tiles by agent type:")
            for agent_label, count in agent_counts:
                print(f"  • {agent_label}: {count} tiles")
    else:
        print("\n❌ Failed to populate tiles. Check the error messages above.")

    return success

if __name__ == "__main__":
    try:
        success = populate_database_tiles()
        sys.exit(0 if success else 1)
    except KeyboardInterrupt:
        print("\n\n⏹️  Operation cancelled by user.")
        sys.exit(1)
    except Exception as e:
        print(f"\n💥 Unexpected error: {e}")
        sys.exit(1)