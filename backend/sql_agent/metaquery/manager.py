"""
Manager for DDL vector stores
Handles lifecycle of SQLVectorStore instances using pgvector backend
"""

from typing import Dict, List, Optional, TYPE_CHECKING
import logging

# Use TYPE_CHECKING to avoid circular imports
if TYPE_CHECKING:
    from backend.sql_agent.metaquery.vectorstore.sql_store import SQLVectorStore

try:
    # Try absolute import for when running from project root
    from backend.pgvector_store import get_vector_store
except ImportError:
    # Fallback for when running from backend directory
    from pgvector_store import get_vector_store

logger = logging.getLogger(__name__)


class MetaQueryManager:
    """
    Manager for SQL generation using SQLVectorStore (pgvector backend)

    Note: Caching removed for simplicity and stateless operation.
    Each generate_sql() call instantiates a fresh SQLVectorStore.
    This eliminates state management complexity and makes requests independent.
    """

    _config: Dict = {}

    @classmethod
    def initialize(cls, config: Dict) -> None:
        """
        Initialize MetaQueryManager with configuration

        Args:
            config: Configuration dict with LLM settings
        """
        cls._config = config
        logger.info(f"MetaQueryManager initialized with config: {list(config.keys())}")

    @classmethod
    def create_for_table(cls, table_name: str, ddl: str) -> "SQLVectorStore":
        """
        Create a new vector store instance for a table

        Note: This method now instantiates and returns a fresh SQLVectorStore
        without caching. Retained for backward compatibility with sql_ingest.py.

        Args:
            table_name: Name of the table
            ddl: DDL statement to store

        Returns:
            SQLVectorStore instance (not cached)
        """
        try:
            from backend.sql_agent.metaquery.vectorstore.sql_store import SQLVectorStore
        except ImportError:
            from sql_agent.metaquery.vectorstore.sql_store import SQLVectorStore

        logger.info(f"Creating SQLVectorStore instance for table: {table_name}")

        # Create new instance (NOT cached - returned directly)
        instance = SQLVectorStore(
            config=cls._config,
            table_name=table_name
        )

        # Note: DDL is now stored deterministically in reports.schema_ddl
        # No longer stored in pgvector. SQLVectorStore.get_related_ddl()
        # queries Report directly.

        logger.info(f"✓ Created SQLVectorStore instance for {table_name}")
        return instance

    @classmethod
    def generate_sql(
        cls,
        table_name: str,
        question: str,
        retry_context: Optional[List[Dict]] = None,
        execution_plan: Optional[Dict] = None,
        generation_mode: str = "simple",
        mode_context: Optional[Dict] = None,
        column_samples: Optional[Dict] = None,
        sample_rows: Optional[List[Dict]] = None
    ) -> str:
        """
        Generate SQL for a question about a specific table

        Instantiates a fresh SQLVectorStore on-demand (no caching).
        Each call is independent and stateless.

        Args:
            table_name: Which table to query
            question: Natural language question
            retry_context: Optional list of previous failed attempts
            execution_plan: Optional execution plan from query planning
            generation_mode: "simple" (default), "multi_first", or "followup"
            mode_context: Additional context for the mode
            column_samples: Optional dict of sample values per column
            sample_rows: Optional list of actual data rows

        Returns:
            Generated SQL string
        """
        try:
            from backend.sql_agent.metaquery.vectorstore.sql_store import SQLVectorStore
        except ImportError:
            from sql_agent.metaquery.vectorstore.sql_store import SQLVectorStore

        print(f"[MetaQueryManager.generate_sql] Generating SQL for table: {table_name}")
        print(f"[MetaQueryManager.generate_sql] Question: {question[:100]}")
        logger.info(f"Generating SQL for {table_name}: {question[:100]}")
        if retry_context:
            logger.info(f"  Including retry context with {len(retry_context)} previous attempts")

        # Instantiate SQLVectorStore on-demand (not cached)
        instance = SQLVectorStore(
            config=cls._config,
            table_name=table_name
        )
        print(f"[MetaQueryManager.generate_sql] Created fresh SQLVectorStore instance for {table_name}")

        # Generate SQL using the instance
        result = instance.generate_sql(
            question,
            retry_context=retry_context,
            execution_plan=execution_plan,
            generation_mode=generation_mode,
            mode_context=mode_context,
            column_samples=column_samples,
            sample_rows=sample_rows
        )
        print(f"[MetaQueryManager.generate_sql] Generated SQL: {result[:200]}")
        return result

    @classmethod
    def list_tables(cls) -> List[str]:
        """
        List all tables with cached instances

        DEPRECATED: No longer maintains a cache of instances.
        Returns empty list for backward compatibility.

        Returns:
            Empty list
        """
        logger.info("list_tables() called - caching removed, returning empty list")
        return []

    @classmethod
    def clear_all(cls) -> None:
        """
        Clear all cached instances

        DEPRECATED: No longer maintains a cache, so nothing to clear.
        Included for backward compatibility.
        """
        logger.info("clear_all() called - caching removed, no-op")

    @classmethod
    def health_check(cls) -> Dict:
        """
        Check if vector store is healthy

        Returns:
            Health status
        """
        return get_vector_store().health_check()
