"""
SAP Extension for connecting to SAP ERP systems.

This is a stub implementation. The SAP team will implement the actual
connection and extraction logic here.

Implementation Guide:
1. Inherit from DataSource
2. Use pyrfc library for SAP RFC calls
3. Return data as CSV bytes from ingest()
4. Implement validate() to test SAP connection
"""

import logging
from typing import Dict, Any, Tuple, Optional
from extensions.base import DataSource

logger = logging.getLogger(__name__)


class SAPExtension(DataSource):
    """
    SAP ERP extension (stub implementation).

    Configuration should include:
    {
        "host": "sap-prod.example.com",
        "port": 3200,
        "client": "100",
        "user": "DATAEXPORT_USER",
        "password": "encrypted_vault_ref",
        "extraction_module": "FICO",
        "sap_table": "MKPF"
    }
    """

    def validate(self) -> Tuple[bool, Optional[str]]:
        """
        Validate SAP connection.

        Implementation required: Use pyrfc to test RFC connection.
        """
        logger.warning(
            "[SAPExtension.validate] SAP extension is a stub. "
            "SAP team must implement RFC connection logic."
        )
        return (
            False,
            "SAP extension not yet implemented. "
            "Awaiting SAP team implementation.",
        )

    def ingest(self) -> bytes:
        """
        Extract data from SAP and return as CSV bytes.

        Implementation required: Use pyrfc to call extraction module.
        """
        raise NotImplementedError(
            "SAP extraction not yet implemented. "
            "SAP team must implement RFC extraction logic."
        )

    def get_metadata(self) -> Dict[str, Any]:
        """Return SAP extraction metadata."""
        return {
            "source_identifier": f"SAP {self.config.get('sap_table', 'unknown')}",
            "status": "not_implemented",
        }
