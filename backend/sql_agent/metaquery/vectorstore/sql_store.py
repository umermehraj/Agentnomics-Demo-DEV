"""
SQL Vector Store using PostgreSQL pgvector
Vector embeddings for SQL generation context and schema retrieval
Uses pgvector backend for semantic search and deterministic DDL retrieval
"""

from typing import List, Dict
import logging

try:
    from backend.sql_generation.csv_analyzer import normalize_table_name
except ImportError:
    from sql_generation.csv_analyzer import normalize_table_name

try:
    from backend.pgvector_store import get_vector_store
except ImportError:
    from pgvector_store import get_vector_store

try:
    from sql_agent.metaquery.llm.openai_chat import OpenAIChat
except ImportError:
    from backend.sql_agent.metaquery.llm.openai_chat import OpenAIChat

logger = logging.getLogger(__name__)


class SQLVectorStore(OpenAIChat):
    """
    SQL Vector Store using pgvector backend
    Manages vector embeddings and deterministic schema retrieval for SQL generation
    Replaces ChromaDB with unified pgvector storage for production scalability
    """

    def __init__(self, config=None, table_name: str = None):
        """
        Initialize vector store for a table

        Args:
            config: Configuration dict (for backward compatibility)
            table_name: Name of the table
        """
        OpenAIChat.__init__(self, config)

        if not table_name:
            raise ValueError("table_name is required")

        self.table_name = normalize_table_name(table_name)
        logger.debug(f"[SQLVectorStore] Normalized table_name: {table_name} → {self.table_name}")
        self.store = get_vector_store()
        # For backward compatibility with old code expecting chromadb_path
        self.chromadb_path = f"pgvector://{table_name}"
        logger.info(f"Initialized SQLVectorStore (pgvector backend) for table: {table_name}")

    def add_ddl(self, ddl: str, table_name: str = None) -> str:
        """
        Add a DDL statement

        Args:
            ddl: SQL DDL statement
            table_name: Expected to match self.table_name (safety check)

        Returns:
            Document ID
        """
        if table_name and table_name != self.table_name:
            raise ValueError(
                f"DDL table_name mismatch: {table_name} != {self.table_name}"
            )

        doc_id = self.store.add_ddl(self.table_name, ddl)
        logger.info(f"Stored DDL for {self.table_name}: {len(ddl)} chars")
        return doc_id

    def get_related_ddl(self, question: str, limit: int = None) -> List[str]:
        """
        Get DDL statement for this table (deterministic, not semantic search).

        Fetches schema_ddl directly from Report table by db_table_name.
        This ensures deterministic, fast DDL retrieval without pgvector duplicates.

        Args:
            question: Query text (ignored - DDL is deterministic by table_name)
            limit: Maximum results (ignored - always returns single DDL per table)

        Returns:
            List with single DDL statement for this table
        """
        print(f"[SQLVectorStore.get_related_ddl] Getting DDL for table: {self.table_name}")
        logger.info(f"Retrieving DDL for {self.table_name} (deterministic from Report)")

        try:
            # Import Report model locally to avoid circular imports
            try:
                from backend.models_phase1 import Report
            except ImportError:
                from models_phase1 import Report

            # Fetch Report by table name
            report = Report.query.filter_by(db_table_name=self.table_name).first()

            if not report or not report.schema_ddl:
                print(f"[SQLVectorStore.get_related_ddl] WARNING: No schema_ddl found for table {self.table_name}")
                logger.warning(f"No schema_ddl found for table {self.table_name}")
                return []

            # Return as single-element list for backward compatibility
            ddl_list = [report.schema_ddl]
            print(f"[SQLVectorStore.get_related_ddl] Retrieved deterministic DDL ({len(report.schema_ddl)} chars)")
            logger.info(f"Retrieved deterministic DDL for {self.table_name} ({len(report.schema_ddl)} chars)")

            return ddl_list

        except Exception as e:
            print(f"[SQLVectorStore.get_related_ddl] ERROR fetching DDL: {e}")
            logger.error(f"Error fetching DDL for {self.table_name}: {e}")
            return []

    def generate_sql(self, question: str, retry_context: List[Dict] = None,
                    execution_plan: dict = None, generation_mode: str = "simple",
                    mode_context: dict = None, column_samples: dict = None,
                    sample_rows: List[Dict] = None) -> str:
        """
        Generate SQL using DDL context from pgvector
        Sprint 3: Supports mode-aware SQL generation

        Args:
            question: Natural language question
            retry_context: Optional list of previous failed attempts
            execution_plan: Optional execution plan from query planning (Sprint 3)
            generation_mode: "simple" (default), "multi_first", or "followup" (Sprint 3)
            mode_context: Additional context for the mode
            column_samples: Optional dict of sample values per column {col_name: [val1, val2, ...]}
            sample_rows: Optional list of actual data rows [{col: val, ...}, ...]

        Returns:
            Generated SQL
        """
        print(f"[SQLVectorStore.generate_sql] Called for table: {self.table_name}")
        print(f"[SQLVectorStore.generate_sql] Question: {question[:100]}")
        logger.info(f"generate_sql called for table: {self.table_name} (mode: {generation_mode})")

        # Retrieve relevant DDL
        ddl_context_list = self.get_related_ddl(question)
        ddl_context = "\n".join(ddl_context_list) if ddl_context_list else ""

        print(f"[SQLVectorStore.generate_sql] DDL context length: {len(ddl_context)} chars")
        if ddl_context:
            print(f"[SQLVectorStore.generate_sql] DDL context (first 300 chars): {ddl_context[:300]}")
        else:
            print(f"[SQLVectorStore.generate_sql] WARNING: EMPTY DDL CONTEXT!")
        logger.info(f"DDL context length: {len(ddl_context)} chars")
        if not ddl_context:
            logger.warning(f"EMPTY DDL CONTEXT - pgvector retrieval returned nothing!")

        # Use parent class method to generate SQL
        # Sprint 3: Pass mode information to parent
        result = super().generate_sql(
            question, ddl_context, retry_context=retry_context,
            execution_plan=execution_plan, generation_mode=generation_mode,
            mode_context=mode_context, column_samples=column_samples,
            sample_rows=sample_rows
        )
        print(f"[SQLVectorStore.generate_sql] Generated SQL (first 300 chars): {result[:300]}")
        return result

    def get_table_schema(self) -> str:
        """
        Get the full table schema/DDL for query planning
        Sprint 3: Used by query_planning_node to understand table structure

        Returns:
            DDL statement(s) describing the table
        """
        print(f"[SQLVectorStore.get_table_schema] Getting schema for table: {self.table_name}")
        logger.info(f"Getting table schema for: {self.table_name}")

        # Retrieve all DDL documents (not just relevant ones)
        # Use a generic query to get all DDL
        ddl_context_list = self.get_related_ddl("table schema structure columns", limit=10)
        ddl_context = "\n".join(ddl_context_list) if ddl_context_list else ""

        if not ddl_context:
            # If no DDL found, log warning
            logger.warning(f"No table schema found for {self.table_name}")
            ddl_context = f"-- Table: {self.table_name} (schema not available)"

        return ddl_context
