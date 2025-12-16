# manual_ingest.py

import os
from csv_ingestion import ingest_tabular_as_documents
from llama_index.core import VectorStoreIndex

os.environ["OPENAI_API_KEY"] = "ADD YOUR KEY HERE"

project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
report_name = "REBATE-MARGINS"  # THIS WILL BE THE NAME OF THE /STORES
filename = "rebate_margins.csv"  # THE ACTUAL CSV NAME

# Step 1: Load CSV from /reports
csv_path = os.path.join(project_root, "frontend", "public", "reports", filename)
docs = ingest_tabular_as_documents(csv_path, group_size=3)

# Step 2: Create and persist index
persist_dir = os.path.join(project_root, "stores", report_name.upper().replace(" ", "-"))
os.makedirs(persist_dir, exist_ok=True)

index = VectorStoreIndex.from_documents(docs)
index.storage_context.persist(persist_dir=persist_dir)

print(f"Store created at: {persist_dir}")
