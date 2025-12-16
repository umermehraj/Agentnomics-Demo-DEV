#!/usr/bin/env python3
"""
Backfill report_title in common_prompts table using workflows/*.csv
and matching against agent_items for correct report titles.
"""

import os
import csv
from dotenv import load_dotenv
from flask import Flask

from backend.models import db, CommonPrompt, AgentItem

WORKFLOWS_DIR = "frontend/public/workflows"

def slug_to_filename(title: str) -> str:
    """
    Convert report title to the workflow filename format.
    Example: 'Cisco Inventory' -> 'cisco-inventory.csv'
    """
    return title.lower().replace(" ", "-") + ".csv"

def create_app():
    """Minimal Flask app just for DB access"""
    project_root = os.path.dirname(os.path.abspath(__file__))
    load_dotenv(dotenv_path=os.path.join(project_root, '.env'))

    app = Flask(__name__)
    database_url = os.getenv("DATABASE_URL")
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

def main():
    app = create_app()
    with app.app_context():
        updated = 0

        # Loop through all AgentItems (each report)
        items = AgentItem.query.all()
        for item in items:
            workflow_filename = slug_to_filename(item.title)
            workflow_path = os.path.join(WORKFLOWS_DIR, workflow_filename)

            if not os.path.exists(workflow_path):
                print(f"⚠️  No workflow file found for {item.title} ({workflow_filename})")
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
                        print(f"✅ Mapped '{prompt.name}' → {item.title}")

        db.session.commit()
        print(f"\n🎉 Finished: Backfilled {updated} prompts with correct report_title")

if __name__ == "__main__":
    main()
