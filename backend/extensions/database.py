"""
Database Extension for connecting to external databases.

This is a stub implementation. Teams can implement connections to
PostgreSQL, MySQL, Snowflake, or other databases here.

Implementation Guide:
1. Inherit from DataSource
2. Use appropriate database driver (psycopg2, mysql-connector, etc.)
3. Query the source_table and return results as CSV bytes
4. Implement validate() to test database connection
"""

import logging
from typing import Dict, Any, Tuple, Optional
from extensions.base import DataSource

logger = logging.getLogger(__name__)


class DatabaseExtension(DataSource):
    """
    External database extension (stub implementation).

    Configuration should include:
    {
        "db_type": "postgresql",
        "host": "warehouse.internal",
        "port": 5432,
        "database": "analytics",
        "user": "readonly_user",
        "password": "encrypted_vault_ref",
        "schema": "public",
        "source_table": "transactions"
    }
    """

    def validate(self) -> Tuple[bool, Optional[str]]:
        """
        Validate database connection.

        Implementation required: Use appropriate driver to test connection.
        """
        logger.warning(
            "[DatabaseExtension.validate] Database extension is a stub. "
            "Implement connection logic for your database type."
        )
        return (
            False,
            "Database extension not yet implemented. "
            "Teams must implement database-specific connection logic.",
        )

    def ingest(self) -> bytes:
        """
        Query source table and return results as CSV bytes.

        Implementation required: Query database and convert to CSV.
        """
        raise NotImplementedError(
            "Database extraction not yet implemented. "
            "Teams must implement database-specific query logic."
        )

    def get_metadata(self) -> Dict[str, Any]:
        """Return database query metadata."""
        return {
            "source_identifier": (
                f"{self.config.get('db_type', 'unknown')}://"
                f"{self.config.get('host', 'unknown')}/"
                f"{self.config.get('source_table', 'unknown')}"
            ),
            "status": "not_implemented",
        }
