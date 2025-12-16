# backend/ingestion/__init__.py

"""
Modular ingestion layer for Agentnomics.

This package defines:
- A base interface for data source extensions
- Concrete extensions (CSV, SAP, DB, etc.)
- Core helpers for turning extension output into tables / indices
"""

from .extension_base import DataSourceExtension
from .dataset_format import IngestibleDataset
