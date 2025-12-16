# backend/ingestion/ingestion_core.py

from sqlalchemy import text
from typing import Optional

from .dataset_format import IngestibleDataset
from models import db  # same style used in server.py



def create_table_from_dataset(dataset: IngestibleDataset, schema_only: bool = False) -> str:
    """
    Create a Postgres table from an IngestibleDataset.
    Optionally skip inserts (schema_only=True).

    This will be used in the new ingestion pipeline.
    For now, it is not wired into existing endpoints.
    """

    table_name = dataset.table_name
    schema = dataset.schema
    rows = dataset.rows

    # Build CREATE TABLE IF NOT EXISTS
    column_defs = ", ".join(f'"{col}" {dtype}' for col, dtype in schema.items())
    create_sql = f'CREATE TABLE IF NOT EXISTS "{table_name}" ({column_defs});'

    db.session.execute(text(create_sql))

    if not schema_only and rows:
        cols = list(schema.keys())
        col_list_sql = ", ".join(f'"{c}"' for c in cols)
        placeholders = ", ".join(f":{c}" for c in cols)
        insert_sql = text(
            f'INSERT INTO "{table_name}" ({col_list_sql}) VALUES ({placeholders})'
        )

        for row in rows:
            db.session.execute(insert_sql, row)

    db.session.commit()
    return table_name
