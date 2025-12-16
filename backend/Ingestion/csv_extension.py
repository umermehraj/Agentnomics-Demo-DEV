# backend/ingestion/csv_extension.py

import os
import pandas as pd
from typing import Optional

from .extension_base import DataSourceExtension
from .dataset_format import IngestibleDataset


class CSVExtension(DataSourceExtension):
    """
    CSV-based ingestion extension.

    This is a thin wrapper around pandas that produces
    an IngestibleDataset from a CSV/TSV/Excel file.
    """

    def __init__(self, file_path: str, table_name: Optional[str] = None):
        self.file_path = file_path
        self._df: Optional[pd.DataFrame] = None
        self._table_name = table_name or self._infer_table_name()

    def _infer_table_name(self) -> str:
        base = os.path.basename(self.file_path)
        name = os.path.splitext(base)[0]
        # simple normalization for Postgres
        return name.lower().replace("-", "_").replace(" ", "_")

    def validate(self) -> bool:
        # Basic check: file exists and is readable
        return os.path.exists(self.file_path) and os.path.getsize(self.file_path) > 0

    def extract(self):
        if self.file_path.endswith((".xlsx", ".xls")):
            self._df = pd.read_excel(self.file_path)
        elif self.file_path.endswith(".tsv"):
            self._df = pd.read_csv(self.file_path, sep="\t")
        else:
            self._df = pd.read_csv(self.file_path)

    def transform(self) -> IngestibleDataset:
        if self._df is None:
            raise RuntimeError("CSVExtension.transform() called before extract()")

        df = self._df

        # Infer a simple Postgres-friendly schema
        schema = {}
        for col in df.columns:
            dtype = str(df[col].dtype)
            if dtype.startswith("int"):
                schema[col] = "INTEGER"
            elif dtype.startswith("float"):
                schema[col] = "DOUBLE PRECISION"
            elif dtype.startswith("bool"):
                schema[col] = "BOOLEAN"
            else:
                schema[col] = "TEXT"

        rows = df.to_dict(orient="records")

        return IngestibleDataset(
            table_name=self._table_name,
            schema=schema,
            rows=rows,
        )
