#!/usr/bin/env python3
"""
Option B: Duplicate CAQs into each report.
Each CSV in manual_mappings/ is treated as belonging to that report title.
Every Task,Description row will be ensured to exist in common_prompts for that report_title,
with the correct agent_label populated.
"""

import os
import csv
from dotenv import load_dotenv
from flask import Flask
from backend.models import db, CommonPrompt, AgentItem, AgentCategory

MAPPING_DIR = "manual_mappings"

def create_app():
    project_root = os.path.dirname(os.path.abspath(__file__))
    load_dotenv(dotenv_path=os.path.join(project_root, '.env'))

    app = Flask(__name__)
    db_url = os.getenv("DATABASE_URL") or f"postgresql://{os.getenv('DB_USER','postgres')}:{os.getenv('DB_PASSWORD','password')}@{os.getenv('DB_HOST','localhost')}:{os.getenv('DB_PORT','5432')}/{os.getenv('DB_NAME','agentnomics')}"
    app.config['SQLALCHEMY_DATABASE_URI'] = db_url
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    db.init_app(app)
    return app

def main():
    app = create_app()
    with app.app_context():
        added, skipped = 0, 0

        # Build mapping: report_title → agent_label
        report_to_agent = {}
        items = AgentItem.query.join(AgentCategory, AgentItem.category_id == AgentCategory.id).all()
        for item in items:
            report_to_agent[item.title] = item.category.label

        for fname in os.listdir(MAPPING_DIR):
            if not fname.endswith(".csv"):
                continue
            report_title = os.path.splitext(fname)[0]  # filename without .csv
            path = os.path.join(MAPPING_DIR, fname)

            agent_label = report_to_agent.get(report_title)
            if not agent_label:
                print(f"⚠️  Could not find agent_label for report: {report_title}")
                continue

            with open(path, newline="", encoding="utf-8") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    task = (row.get("Task") or "").strip()
                    desc = (row.get("Description") or "").strip()
                    if not task or not desc:
                        continue

                    # Check if this exact CAQ already exists for this report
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
                    print(f"✅ Added '{task}' → {report_title} (Agent: {agent_label})")

        db.session.commit()
        print(f"\n🎉 Done. Added {added} new prompts, skipped {skipped} already present.")

if __name__ == "__main__":
    main()
