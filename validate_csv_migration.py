#!/usr/bin/env python3
"""
CSV Migration Validation Script

This script validates that the CSV data migration was successful and tests
all the populated data in the database.
"""

import sys
import os
from pathlib import Path
import pandas as pd

# Add backend to path for imports
sys.path.append('backend')

from backend.models import db, AgentCategory, AgentItem, DashboardTile, CommonPrompt

def validate_database_schema():
    """Validate that all required tables exist and have data."""
    print("🔍 Validating database schema and data...")

    try:
        # Test basic queries
        categories = db.session.query(AgentCategory).all()
        items = db.session.query(AgentItem).all()
        tiles = db.session.query(DashboardTile).all()
        prompts = db.session.query(CommonPrompt).all()

        print(f"  ✅ AgentCategory table: {len(categories)} records")
        print(f"  ✅ AgentItem table: {len(items)} records")
        print(f"  ✅ DashboardTile table: {len(tiles)} records")
        print(f"  ✅ CommonPrompt table: {len(prompts)} records")

        return True, {
            'categories': categories,
            'items': items,
            'tiles': tiles,
            'prompts': prompts
        }

    except Exception as e:
        print(f"  ❌ Database validation failed: {e}")
        return False, {}

def validate_csv_file_coverage():
    """Check that all CSV files have corresponding agent items."""
    print("\n📄 Validating CSV file coverage...")

    reports_dir = Path('frontend/public/reports')
    csv_files = list(reports_dir.glob('*.csv'))

    with app.app_context():
        items = db.session.query(AgentItem).all()
        item_files = [item.file for item in items if item.file]

    missing_files = []
    covered_files = []

    for csv_file in csv_files:
        if csv_file.name in item_files:
            covered_files.append(csv_file.name)
        else:
            missing_files.append(csv_file.name)

    print(f"  ✅ CSV files covered: {len(covered_files)}/{len(csv_files)}")

    if missing_files:
        print(f"  ⚠️  Missing coverage for: {', '.join(missing_files)}")
    else:
        print(f"  ✅ All CSV files have agent items")

    return len(missing_files) == 0

def validate_relationships():
    """Validate foreign key relationships between tables."""
    print("\n🔗 Validating table relationships...")

    with app.app_context():
        # Check AgentItem -> AgentCategory relationships
        items_without_category = db.session.query(AgentItem).filter(
            ~AgentItem.category_id.in_(
                db.session.query(AgentCategory.id)
            )
        ).count()

        # Check that categories have items
        categories_with_items = db.session.query(AgentCategory).join(AgentItem).distinct().count()
        total_categories = db.session.query(AgentCategory).count()

        total_items = db.session.query(AgentItem).count()
        print(f"  ✅ Items with valid categories: {total_items - items_without_category}/{total_items}")
        print(f"  ✅ Categories with items: {categories_with_items}/{total_categories}")

        if items_without_category > 0:
            print(f"  ⚠️  {items_without_category} items have invalid category references")

        return items_without_category == 0

def validate_dashboard_tiles():
    """Validate dashboard tile data and stored content."""
    print("\n📊 Validating dashboard tiles...")

    with app.app_context():
        tiles = db.session.query(DashboardTile).all()

        valid_tiles = 0
        invalid_tiles = []

        for tile in tiles:
            is_valid = True
            issues = []

            # Check required fields
            if not tile.name:
                issues.append("missing name")
                is_valid = False

            if not tile.query:
                issues.append("missing query")
                is_valid = False

            if not tile.agent_label:
                issues.append("missing agent_label")
                is_valid = False

            # Validate stored_content if present
            if tile.stored_content:
                try:
                    import json
                    json.loads(tile.stored_content)
                except:
                    issues.append("invalid JSON in stored_content")
                    is_valid = False

            if is_valid:
                valid_tiles += 1
            else:
                invalid_tiles.append((tile.name, issues))

        print(f"  ✅ Valid tiles: {valid_tiles}/{len(tiles)}")

        if invalid_tiles:
            for tile_name, issues in invalid_tiles:
                print(f"  ⚠️  {tile_name}: {', '.join(issues)}")

        return len(invalid_tiles) == 0

def validate_file_access():
    """Test that CSV files referenced in agent items are accessible."""
    print("\n📁 Validating file access...")

    reports_dir = Path('frontend/public/reports')
    accessible_files = 0
    inaccessible_files = []

    with app.app_context():
        items = db.session.query(AgentItem).all()

        for item in items:
            if item.file:
                file_path = reports_dir / item.file
                if file_path.exists() and file_path.is_file():
                    try:
                        # Try to read the file
                        df = pd.read_csv(file_path)
                        accessible_files += 1
                    except Exception as e:
                        inaccessible_files.append((item.file, f"read error: {e}"))
                else:
                    inaccessible_files.append((item.file, "file not found"))

    total_files = len([item for item in db.session.query(AgentItem).all() if item.file])
    print(f"  ✅ Accessible files: {accessible_files}/{total_files}")

    if inaccessible_files:
        for filename, error in inaccessible_files:
            print(f"  ❌ {filename}: {error}")

    return len(inaccessible_files) == 0

def validate_data_integrity():
    """Perform data integrity checks."""
    print("\n🔒 Validating data integrity...")

    with app.app_context():
        # Check for duplicate UUIDs in dashboard tiles
        tiles = db.session.query(DashboardTile).all()
        uuids = [tile.uuid for tile in tiles]
        unique_uuids = set(uuids)

        duplicate_uuids = len(uuids) - len(unique_uuids)

        # Check for empty or null critical fields
        empty_names = db.session.query(AgentCategory).filter(
            (AgentCategory.label == '') | (AgentCategory.label.is_(None))
        ).count()

        empty_item_titles = db.session.query(AgentItem).filter(
            (AgentItem.title == '') | (AgentItem.title.is_(None))
        ).count()

        total_categories = db.session.query(AgentCategory).count()
        total_items = db.session.query(AgentItem).count()

        print(f"  ✅ Unique tile UUIDs: {len(unique_uuids)}/{len(uuids)}")
        print(f"  ✅ Categories with names: {total_categories - empty_names}/{total_categories}")
        print(f"  ✅ Items with titles: {total_items - empty_item_titles}/{total_items}")

        if duplicate_uuids > 0:
            print(f"  ⚠️  {duplicate_uuids} duplicate UUIDs found")

        return duplicate_uuids == 0 and empty_names == 0 and empty_item_titles == 0

def test_api_endpoints():
    """Test basic API functionality (if server is running)."""
    print("\n🌐 Testing API endpoints...")

    try:
        import requests

        # Test basic endpoints
        base_url = "http://localhost:5001"

        endpoints = [
            "/api/categories",
            "/api/items",
            "/api/tiles",
            "/api/prompts"
        ]

        successful_tests = 0

        for endpoint in endpoints:
            try:
                response = requests.get(f"{base_url}{endpoint}", timeout=5)
                if response.status_code == 200:
                    data = response.json()
                    print(f"  ✅ {endpoint}: {response.status_code} ({len(data) if isinstance(data, list) else 'OK'})")
                    successful_tests += 1
                else:
                    print(f"  ⚠️  {endpoint}: {response.status_code}")
            except requests.exceptions.RequestException as e:
                print(f"  ❌ {endpoint}: Connection failed")

        if successful_tests == 0:
            print(f"  ℹ️  No API endpoints accessible (server may not be running)")
            return None

        return successful_tests == len(endpoints)

    except ImportError:
        print(f"  ℹ️  Requests library not available, skipping API tests")
        return None

def run_comprehensive_validation():
    """Run all validation tests and provide a summary."""
    print("🔍 CSV Migration Validation Report")
    print("="*60)

    test_results = []

    # Database schema validation
    schema_valid, data = validate_database_schema()
    test_results.append(("Database Schema", schema_valid))

    if schema_valid:
        # File coverage validation
        coverage_valid = validate_csv_file_coverage()
        test_results.append(("CSV File Coverage", coverage_valid))

        # Relationship validation
        relationships_valid = validate_relationships()
        test_results.append(("Table Relationships", relationships_valid))

        # Dashboard tiles validation
        tiles_valid = validate_dashboard_tiles()
        test_results.append(("Dashboard Tiles", tiles_valid))

        # File access validation
        files_valid = validate_file_access()
        test_results.append(("File Access", files_valid))

        # Data integrity validation
        integrity_valid = validate_data_integrity()
        test_results.append(("Data Integrity", integrity_valid))

        # API endpoint testing
        api_result = test_api_endpoints()
        if api_result is not None:
            test_results.append(("API Endpoints", api_result))

    # Print summary
    print("\n" + "="*60)
    print("📋 Validation Summary")
    print("="*60)

    passed_tests = 0
    total_tests = len(test_results)

    for test_name, result in test_results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"  {status} {test_name}")
        if result:
            passed_tests += 1

    print(f"\n📊 Overall Results: {passed_tests}/{total_tests} tests passed")

    if passed_tests == total_tests:
        print("🎉 All validation tests passed! Migration was successful.")
        return True
    else:
        print("⚠️  Some validation tests failed. Please review the issues above.")
        return False

def create_app():
    """Create Flask app for database operations."""
    from flask import Flask
    import os
    from dotenv import load_dotenv

    # Load environment variables
    project_root = os.path.dirname(os.path.abspath(__file__))
    load_dotenv(dotenv_path=os.path.join(project_root, '.env'))

    app = Flask(__name__)

    # Database configuration
    database_url = os.getenv('DATABASE_URL')
    if database_url:
        app.config['SQLALCHEMY_DATABASE_URI'] = database_url
    else:
        # Fallback to individual environment variables
        db_host = os.getenv('DB_HOST', 'localhost')
        db_port = os.getenv('DB_PORT', '5432')
        db_name = os.getenv('DB_NAME', 'agentnomics')
        db_user = os.getenv('DB_USER', 'postgres')
        db_password = os.getenv('DB_PASSWORD', 'password')
        app.config['SQLALCHEMY_DATABASE_URI'] = f'postgresql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}'

    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    # Initialize database
    db.init_app(app)

    return app

def main():
    """Main validation function."""
    global app
    app = create_app()

    with app.app_context():
        return run_comprehensive_validation()

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)