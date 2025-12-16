#!/usr/bin/env python3
"""
Repair Database Links

This script safely updates existing rows in the database:
  • Backfills report_file and report_path in dashboard_tiles if missing
  • Backfills report_title in common_prompts if missing

It will NOT clear or delete any data.
"""

import os
import sys
from pathlib import Path

# Add backend to path for imports
sys.path.append('backend')

from backend.models import db, AgentCategory, AgentItem, DashboardTile, CommonPrompt


def create_app():
    """Create Flask app for database operations."""
    from flask import Flask
    from dotenv import load_dotenv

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


def repair_database_links():
    """Repair missing report_file/report_path in DashboardTiles and report_title in CommonPrompts."""
    print("🔧 Repairing database without deleting existing data...")

    items = db.session.query(AgentItem).join(AgentCategory, AgentItem.category_id == AgentCategory.id).all()

    # Build lookup: agent_label → first available item’s file/path
    mapping = {}
    for item in items:
        if item.category.label not in mapping:
            mapping[item.category.label] = {
                "file": item.file,
                "path": item.path,
                "title": item.title,
            }

    # Fix DashboardTiles
    updated_tiles = 0
    tiles = db.session.query(DashboardTile).all()
    for tile in tiles:
        if not tile.report_file or not tile.report_path:
            m = mapping.get(tile.agent_label)
            if m:
                tile.report_file = m["file"]
                tile.report_path = m["path"]
                updated_tiles += 1

    # Fix CommonPrompts
    updated_prompts = 0
    prompts = db.session.query(CommonPrompt).all()
    for prompt in prompts:
        if not prompt.report_title:
            m = mapping.get(prompt.agent_label)
            if m:
                prompt.report_title = m["title"]
                updated_prompts += 1

    db.session.commit()
    print(f"🎉 Repaired {updated_tiles} dashboard tiles and {updated_prompts} common prompts")


def main():
    app = create_app()
    with app.app_context():
        repair_database_links()


if __name__ == "__main__":
    main()
