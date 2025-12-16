"""
Base class for all data source extensions.

All extensions inherit from DataSource and must implement:
- ingest(): Return CSV-formatted bytes
- validate(): Verify connection/access to data

Optional overrides:
- get_metadata(): Return extension-specific metadata
- refresh(): Update data from source
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Tuple, Optional
import logging

logger = logging.getLogger(__name__)


class DataSource(ABC):
    """
    Abstract base class for all data source extensions.

    Subclasses must implement: ingest(), validate()
    Subclasses should override: get_metadata(), refresh() as needed
    """

    def __init__(self, config: Dict[str, Any]):
        """
        Initialize extension with configuration from data_sources.config

        Args:
            config: Dictionary unpacked from DataSource.config JSONB
                   Example for CSV: {"s3_key": "...", "s3_bucket": "..."}
                   Example for SAP: {"host": "...", "client": "...", ...}
        """
        self.config = config
        self.extension_type = self.__class__.__name__
        logger.info(f"Initialized {self.extension_type} with config keys: {list(config.keys())}")

    @abstractmethod
    def ingest(self) -> bytes:
        """
        Ingest data and return as CSV-like bytes.

        Returns:
            Binary data in CSV format (bytes)
            - First row must be column headers
            - Rows delimited by newlines
            - Can be parsed by pandas.read_csv(io.BytesIO(data))

        Raises:
            Exception: If ingestion fails. Caller will set DataSource.status='error'
        """
        pass

    @abstractmethod
    def validate(self) -> Tuple[bool, Optional[str]]:
        """
        Validate that extension can connect/access data.

        Returns:
            Tuple of (is_valid: bool, error_message: Optional[str])
            - If valid: (True, None)
            - If invalid: (False, "detailed error message")

        Examples:
            - CSV: Check if S3 object exists
            - SAP: Try to authenticate, check if extraction module is available
            - Database: Try to connect, verify source table exists
        """
        pass

    def get_metadata(self) -> Dict[str, Any]:
        """
        Return extension-specific metadata (optional override).

        Used to display info in UI or pass context to ingestion pipeline.

        Returns:
            Dictionary with metadata. Example:
            {
                "source_identifier": "Q4_Sales.csv",
                "data_freshness": "2024-01-15T10:00:00Z",
                "row_count_estimate": 50000,
                "columns_estimate": ["store_id", "sales", "date"]
            }
        """
        return {}

    def refresh(self) -> bytes:
        """
        Refresh data from source (optional override).

        For CSV: Re-download from S3
        For SAP: Re-extract with same query
        For Database: Re-query same table

        Returns:
            Updated CSV-like bytes (same format as ingest())

        Default behavior: Call ingest() again
        """
        logger.info(f"{self.extension_type}.refresh() called, defaulting to ingest()")
        return self.ingest()
