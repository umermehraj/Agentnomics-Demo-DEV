#!/usr/bin/env python3
"""
Database Population from Sidebar Configuration

This script populates the PostgreSQL database from the sidebar_config.json file,
creating agent categories, items, dashboard tiles, and common prompts based on
the JSON configuration structure.

It also:
  • Backfills report_title in common_prompts based on workflows/*.csv
  • Applies manual_mappings/*.csv into common_prompts
"""

import os
import json
from pathlib import Path
from datetime import datetime
import uuid
import sys
import csv

# Add backend to path for imports
sys.path.append('backend')

from backend.models import db, AgentCategory, AgentItem, DashboardTile, CommonPrompt


def create_app():
    """Create Flask app for database operations."""
    from flask import Flask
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
        db_host = os.getenv('DB_HOST', 'localhost')
        db_port = os.getenv('DB_PORT', '5432')
        db_name = os.getenv('DB_NAME', 'agentnomics')
        db_user = os.getenv('DB_USER', 'postgres')
        db_password = os.getenv('DB_PASSWORD', 'password')
        app.config['SQLALCHEMY_DATABASE_URI'] = (
            f'postgresql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}'
        )

    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    db.init_app(app)

    return app


def clear_database():
    """Clear all existing data from the database."""
    print("🗑️  Clearing existing database data...")

    try:
        db.session.query(CommonPrompt).delete()
        db.session.query(DashboardTile).delete()
        db.session.query(AgentItem).delete()
        db.session.query(AgentCategory).delete()

        db.session.commit()
        print("✅ Database cleared successfully")
    except Exception as e:
        print(f"⚠️  Error clearing database: {e}")
        db.session.rollback()
        db.drop_all()
        db.create_all()
        print("✅ Database recreated successfully")


def load_sidebar_config():
    """Load the sidebar configuration from JSON file."""
    config_path = Path('frontend/public/config/sidebar_config.json')

    if not config_path.exists():
        raise FileNotFoundError(f"Sidebar configuration not found at {config_path}")

    with open(config_path, 'r') as f:
        return json.load(f)


def get_csv_file_info(file_path):
    """Get information about a CSV file."""
    try:
        import pandas as pd
        full_path = Path('frontend/public') / file_path.lstrip('/')
        if full_path.exists():
            df = pd.read_csv(full_path)
            return {
                'rows': len(df),
                'columns': len(df.columns),
                'exists': True,
                'file_size': full_path.stat().st_size
            }
    except Exception as e:
        print(f"⚠️  Could not read {file_path}: {e}")

    return {'rows': 0, 'columns': 0, 'exists': False, 'file_size': 0}


def create_categories_and_items(sidebar_config):
    """Create agent categories and items from sidebar configuration."""
    print("📁 Creating agent categories and items...")

    categories_created = []
    items_created = []

    for category_config in sidebar_config:
        # Create main category
        category = AgentCategory(
            label=category_config['label'],
            icon=category_config['icon'],
            description=category_config['description']
        )
        db.session.add(category)
        db.session.flush()
        categories_created.append(category)
        print(f"  ✅ Created category: {category.label}")

        # Items directly under category
        if 'items' in category_config:
            for item_config in category_config['items']:
                csv_info = get_csv_file_info(item_config['file'])

                item = AgentItem(
                    category_id=category.id,
                    title=item_config['title'],
                    path=item_config.get('path', ''),
                    file=item_config['file'].lstrip('/'),
                    description=item_config['description'],
                    icon=item_config.get('icon', '📊')
                )
                db.session.add(item)
                items_created.append(item)
                print(f"    ✅ Created item: {item.title} ({csv_info['rows']} rows)")

        # Nested children
        if 'children' in category_config:
            for child_config in category_config['children']:
                print(f"  📁 Processing {child_config['label']} under {category.label}")
                if 'items' in child_config:
                    for item_config in child_config['items']:
                        csv_info = get_csv_file_info(item_config['file'])
                        item = AgentItem(
                            category_id=category.id,
                            title=item_config['title'],
                            path=item_config.get('path', ''),
                            file=item_config['file'].lstrip('/'),
                            description=item_config['description'],
                            icon=item_config.get('icon', '📊')
                        )
                        db.session.add(item)
                        items_created.append(item)
                        print(f"    ✅ Created item: {item.title} ({csv_info['rows']} rows)")

    db.session.commit()
    return categories_created, items_created


def load_existing_data():
    """Load migration data for dashboard tiles and prompts."""
    dashboard_tiles = []
    common_prompts = []

    dashboard_path = Path('migration_data/dashboard_tiles.json')
    if dashboard_path.exists():
        with open(dashboard_path, 'r') as f:
            dashboard_tiles = json.load(f)

    prompts_path = Path('migration_data/common_prompts.json')
    if prompts_path.exists():
        with open(prompts_path, 'r') as f:
            common_prompts = json.load(f)

    return dashboard_tiles, common_prompts


def create_dashboard_tiles():
    """Create dashboard tiles from migration data."""
    print("📊 Creating dashboard tiles from migration data...")

    dashboard_tiles, _ = load_existing_data()
    tiles_created = []

    for tile_data in dashboard_tiles:
        tile = DashboardTile(
            uuid=tile_data.get('uuid', str(uuid.uuid4())),
            agent_label=tile_data['agent_label'],
            name=tile_data['name'],
            description=tile_data.get('description', ''),
            variables=tile_data.get('variables', ''),
            query=tile_data['query'],
            content_type=tile_data.get('content_type', 'chart'),
            stored_content=tile_data.get('stored_content')
        )
        db.session.add(tile)
        tiles_created.append(tile)
        print(f"  ✅ Created tile: {tile.name}")

    db.session.commit()
    return tiles_created


def create_common_prompts():
    """Create common prompts from migration data."""
    print("💭 Creating common prompts from migration data...")

    _, common_prompts = load_existing_data()
    prompts_created = []

    for prompt_data in common_prompts:
        prompt = CommonPrompt(
            agent_label=prompt_data['agent_label'],
            prompt_text=prompt_data['prompt_text'],
            name=prompt_data['name'],
            workflow_file=prompt_data.get('workflow_file')
        )
        db.session.add(prompt)
        prompts_created.append(prompt)
        print(f"  ✅ Created prompt: {prompt.name} ({prompt.agent_label})")

    db.session.commit()
    return prompts_created


# === NEW: Backfill and Manual CAQs ===

def backfill_report_titles():
    """Ensure common_prompts have correct report_title using workflows/ CSVs."""
    WORKFLOWS_DIR = "frontend/public/workflows"
    updated = 0

    items = AgentItem.query.all()
    for item in items:
        workflow_filename = item.title.lower().replace(" ", "-") + ".csv"
        workflow_path = os.path.join(WORKFLOWS_DIR, workflow_filename)

        if not os.path.exists(workflow_path):
            continue

        with open(workflow_path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                desc = row.get("Description")
                if not desc:
                    continue
                prompt = CommonPrompt.query.filter_by(prompt_text=desc).first()
                if prompt and not prompt.report_title:
                    prompt.report_title = item.title
                    updated += 1

    db.session.commit()
    print(f"🎉 Backfilled {updated} prompts with report_title")


def apply_manual_mappings():
    """Add CAQs from manual_mappings/*.csv into DB for each report_title."""
    MAPPING_DIR = "manual_mappings"
    added, skipped = 0, 0

    # Map report_title → agent_label
    report_to_agent = {}
    items = AgentItem.query.join(AgentCategory, AgentItem.category_id == AgentCategory.id).all()
    for item in items:
        report_to_agent[item.title] = item.category.label

    if not os.path.exists(MAPPING_DIR):
        print("ℹ️ No manual_mappings directory found, skipping.")
        return

    for fname in os.listdir(MAPPING_DIR):
        if not fname.endswith(".csv"):
            continue
        report_title = os.path.splitext(fname)[0]
        path = os.path.join(MAPPING_DIR, fname)

        agent_label = report_to_agent.get(report_title)
        if not agent_label:
            continue

        with open(path, newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                task = (row.get("Task") or "").strip()
                desc = (row.get("Description") or "").strip()
                if not task or not desc:
                    continue
                existing = CommonPrompt.query.filter_by(
                    agent_label=agent_label,
                    report_title=report_title,
                    name=task,
                    prompt_text=desc
                ).first()
                if existing:
                    skipped += 1
                    continue
                cp = CommonPrompt(
                    agent_label=agent_label,
                    report_title=report_title,
                    name=task,
                    prompt_text=desc,
                    workflow_file=f"manual_mappings/{fname}"
                )
                db.session.add(cp)
                added += 1

    db.session.commit()
    print(f"🎉 Manual mappings: added {added}, skipped {skipped}")


def backfill_tile_file_paths():
    """Ensure every DashboardTile has report_file and report_path populated."""
    updated = 0

    # Build a quick lookup: agent_label → first item’s file/path
    items = db.session.query(AgentItem).join(AgentCategory, AgentItem.category_id == AgentCategory.id).all()
    mapping = {}
    for item in items:
        if item.category.label not in mapping:
            mapping[item.category.label] = {
                "file": item.file,
                "path": item.path
            }

    tiles = db.session.query(DashboardTile).all()
    for tile in tiles:
        # Only update if fields are missing
        if not tile.report_file or not tile.report_path:
            m = mapping.get(tile.agent_label)
            if m:
                tile.report_file = m["file"]
                tile.report_path = m["path"]
                updated += 1

    db.session.commit()
    print(f"🎉 Backfilled {updated} tiles with report_file and report_path")


def print_summary(categories, items, tiles, prompts):
    """Print a summary of the population results."""
    print("\n" + "="*60)
    print("🎉 Database Population Summary")
    print("="*60)

    print(f"\n📁 Agent Categories Created: {len(categories)}")
    for category in categories:
        item_count = len([item for item in items if item.category_id == category.id])
        print(f"  • {category.icon} {category.label} ({item_count} items)")

    print(f"\n📄 Agent Items Created: {len(items)}")
    print(f"📊 Dashboard Tiles Created: {len(tiles)}")
    print(f"💭 Common Prompts Created: {len(prompts)}")

    print("\n🚀 Next Steps:")
    print("  1. Start the backend server: python backend/server.py")
    print("  2. Start the frontend: cd frontend && npm start")
    print("  3. Test the sidebar configuration")
    print("  4. Verify dashboard tiles and prompts")
    print("="*60)


def main():
    """Main population function."""
    print("🚀 Starting Database Population from Sidebar Configuration...")
    print("="*60)

    app = create_app()
    with app.app_context():
        db.create_all()
        clear_database()

        try:
            sidebar_config = load_sidebar_config()
        except Exception as e:
            print(f"❌ Failed to load sidebar configuration: {e}")
            return

        categories, items = create_categories_and_items(sidebar_config)
        tiles = create_dashboard_tiles()
        prompts = create_common_prompts()

        # Backfill + manual mappings
        backfill_report_titles()
        apply_manual_mappings()
        backfill_tile_file_paths()

        print_summary(categories, items, tiles, prompts)


if __name__ == "__main__":
    main()
