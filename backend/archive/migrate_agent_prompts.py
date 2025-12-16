# migrate_agent_prompts.py
import json
import os
from server import app, db
from models import AgentCategory

# Load fallback descriptions (from public/config/agent_fallback.json)
config_path = os.path.join(
    os.path.dirname(os.path.dirname(__file__)),
    "frontend", "public", "config", "agent_fallback.json"
)

with open(config_path, "r") as f:
    fallback_data = {a["label"]: a["description"] for a in json.load(f)}


with app.app_context():
    categories = AgentCategory.query.all()
    for cat in categories:
        # 1. Move old description → prompt (if prompt is empty)
        if cat.description and not cat.prompt:
            cat.prompt = cat.description

        # 2. Replace description with fallback (if available)
        if cat.label in fallback_data:
            cat.description = fallback_data[cat.label]

        db.session.add(cat)

    db.session.commit()
    print("✅ Migration complete: prompts preserved, descriptions reset")
