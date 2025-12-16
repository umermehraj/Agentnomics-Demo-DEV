# backend/ingestion/dataset_format.py

from typing import Dict, List, Any


class IngestibleDataset:
    """
    Source-agnostic representation of a tabular dataset
    that is ready to be turned into a Postgres table.

    - table_name: name to use in Postgres
    - schema: {column_name: postgres_type}
    - rows: list of {column_name: value}
    """

    def __init__(self, table_name: str, schema: Dict[str, str], rows: List[Dict[str, Any]]):
        self.table_name = table_name
        self.schema = schema
        self.rows = rows

    def __repr__(self) -> str:
        return f"IngestibleDataset(table={self.table_name!r}, cols={list(self.schema.keys())}, rows={len(self.rows)})"
