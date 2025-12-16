"""
CSV Extension for uploading and ingesting CSV files.

Supports both local file paths and direct CSV bytes.
"""

import io
import logging
from typing import Dict, Any, Tuple, Optional
import pandas as pd
from extensions.base import DataSource

logger = logging.getLogger(__name__)


class CSVExtension(DataSource):
    """
    CSV file extension.

    Configuration can be:
    1. Local file: {"file_path": "/path/to/file.csv"}
    2. Bytes: {"csv_bytes": b"col1,col2\\n..."}
    3. S3 reference: {"s3_key": "...", "s3_bucket": "..."}

    For Phase 1, we support local files and direct bytes.
    S3 support can be added later if needed.
    """

    def validate(self) -> Tuple[bool, Optional[str]]:
        """
        Validate that the CSV file exists and is readable.

        Returns:
            (True, None) if valid
            (False, error_message) if invalid
        """
        try:
            # Get CSV bytes to validate
            csv_bytes = self._get_csv_bytes()

            # Try to read as DataFrame to validate CSV format
            df = pd.read_csv(io.BytesIO(csv_bytes))

            if df.shape[0] == 0:
                return (False, "CSV file is empty")

            if df.shape[1] == 0:
                return (False, "CSV file has no columns")

            logger.info(
                f"[CSVExtension.validate] Valid CSV: {df.shape[0]} rows, {df.shape[1]} columns"
            )
            return (True, None)

        except FileNotFoundError:
            error_msg = f"CSV file not found at {self.config.get('file_path', 'unknown')}"
            logger.error(f"[CSVExtension.validate] {error_msg}")
            return (False, error_msg)

        except pd.errors.ParserError as e:
            error_msg = f"CSV parsing error: {str(e)}"
            logger.error(f"[CSVExtension.validate] {error_msg}")
            return (False, error_msg)

        except Exception as e:
            error_msg = f"CSV validation error: {str(e)}"
            logger.error(f"[CSVExtension.validate] {error_msg}")
            return (False, error_msg)

    def ingest(self) -> bytes:
        """
        Read CSV file and return as bytes.

        Supports:
        - Local file path: Read from disk
        - Direct bytes: Return as-is
        - S3 reference: Download from S3 (future)

        Returns:
            CSV content as bytes, ready for pandas.read_csv(io.BytesIO(data))

        Raises:
            Exception if CSV cannot be read
        """
        try:
            csv_bytes = self._get_csv_bytes()
            logger.info(f"[CSVExtension.ingest] Returning {len(csv_bytes)} bytes")
            return csv_bytes

        except Exception as e:
            logger.error(f"[CSVExtension.ingest] Failed to ingest CSV: {str(e)}")
            raise

    def get_metadata(self) -> Dict[str, Any]:
        """
        Return CSV file metadata.

        Returns:
            Dictionary with file information
        """
        try:
            csv_bytes = self._get_csv_bytes()
            df = pd.read_csv(io.BytesIO(csv_bytes))

            return {
                "source_identifier": self.config.get("original_filename", "unknown.csv"),
                "file_size_bytes": len(csv_bytes),
                "row_count": df.shape[0],
                "column_count": df.shape[1],
                "columns": list(df.columns),
            }

        except Exception as e:
            logger.warning(f"[CSVExtension.get_metadata] Error getting metadata: {str(e)}")
            return {
                "source_identifier": self.config.get("original_filename", "unknown.csv"),
                "error": str(e),
            }

    def _get_csv_bytes(self) -> bytes:
        """
        Helper method to get CSV content as bytes from various sources.

        Returns:
            CSV content as bytes

        Raises:
            ValueError if configuration is invalid
            FileNotFoundError if file doesn't exist
        """
        # Priority: csv_bytes > file_path > s3_key
        if "csv_bytes" in self.config:
            csv_bytes = self.config["csv_bytes"]
            if isinstance(csv_bytes, str):
                csv_bytes = csv_bytes.encode("utf-8")
            return csv_bytes

        elif "file_path" in self.config:
            file_path = self.config["file_path"]
            with open(file_path, "rb") as f:
                return f.read()

        elif "s3_key" in self.config and "s3_bucket" in self.config:
            # S3 support (future implementation)
            raise NotImplementedError("S3 support coming soon")

        else:
            raise ValueError(
                "CSVExtension config must include one of: csv_bytes, file_path, or s3_key"
            )
