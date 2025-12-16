# populate_all.py
import os
import json
from server import app, prettify_filename
from models import db, AgentCategory, AgentItem, CommonPrompt


# --- Step 1: Populate from sidebar_config.json ---
def populate_from_sidebar():
    config_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "frontend", "public", "config", "sidebar_config.json"
    )
    with open(config_path, "r") as f:
        sidebar_data = json.load(f)

    for section in sidebar_data:
        label = section["label"]

        # Ensure AgentCategory exists
        category = AgentCategory.query.filter_by(label=label).first()
        if not category:
            category = AgentCategory(
                label=label,
                icon=section.get("icon", "FileChartColumn"),
                description=section.get("description", "")
            )
            db.session.add(category)
            db.session.flush()

        # Handle direct items
        items = section.get("items", [])

        # Handle nested children items
        for child in section.get("children", []):
            items.extend(child.get("items", []))

        # Ensure AgentItems exist
        for item in items:
            existing = AgentItem.query.filter_by(file=item.get("file")).first()
            if not existing:
                ai = AgentItem(
                    category_id=category.id,
                    title=item.get("title"),
                    path=item.get("path"),
                    file=item.get("file"),
                    description=item.get("description"),
                    icon=item.get("icon")
                )
                db.session.add(ai)


    db.session.commit()
    print("✅ Sidebar population complete.")

# --- Step 2: Backfill missing report titles ---
def backfill_report_titles():
    prompts = CommonPrompt.query.filter(
        (CommonPrompt.report_title == None) | (CommonPrompt.report_title == "")
    ).all()

    for p in prompts:
        # Try to infer from AgentItem.file
        item = AgentItem.query.filter(AgentItem.category.has(label=p.agent_label)).first()
        if item and item.file:
            guessed = prettify_filename(os.path.basename(item.file))
            p.report_title = guessed
            print(f"Backfilled prompt {p.id}: {guessed}")

    db.session.commit()
    print("✅ Report title backfill complete.")

# --- Step 3: Apply manual overrides (minimal, no duplication) ---
def apply_manual_titles():
    overrides = {
        "Procurement Manager": {
            "/reports/Foxconn_Procurement_Manager.csv": "Foxconn Procurement",
        },
        "Inventory Manager": {
            "/reports/Foxconn_Inventory_Manager.csv": "Foxconn Inventory",
        },
    }

    for agent_label, fixes in overrides.items():
        for file, correct_title in fixes.items():
            prompts = CommonPrompt.query.filter_by(agent_label=agent_label).all()
            for p in prompts:
                if not p.report_title or p.report_title.strip() == "":
                    if p.workflow_file and file in p.workflow_file:
                        p.report_title = correct_title
                        print(f"Manually corrected {p.id}: {correct_title}")

    db.session.commit()
    print("✅ Manual report title overrides applied.")

# --- Main Runner ---
if __name__ == "__main__":
    with app.app_context():
        populate_from_sidebar()
        backfill_report_titles()
        apply_manual_titles()
        print("🎉 All population tasks completed successfully.")
