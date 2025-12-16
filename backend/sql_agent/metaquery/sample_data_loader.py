"""
Sample data loader for SQL generation context.

This module provides utilities to fetch actual data samples from tables
to give the LLM concrete examples of data formats and values.
"""

import logging
from typing import Dict, List, Any, Optional, Tuple
from sqlalchemy import text, create_engine
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# Import table name normalization
try:
    from backend.sql_generation.csv_analyzer import normalize_table_name
except ImportError:
    from sql_generation.csv_analyzer import normalize_table_name


def get_column_samples_and_rows(
    table_name: str,
    db_session: Optional[Session] = None,
    num_samples: int = 5,
    num_rows: int = 20,
) -> Tuple[Dict[str, List[Any]], List[Dict[str, Any]]]:
    """
    Fetch sample values and rows from a table for SQL generation context.

    Args:
        table_name: Name of the table to sample from
        db_session: SQLAlchemy session (uses DATABASE_URL if not provided)
        num_samples: Number of distinct samples per column
        num_rows: Number of complete rows to fetch

    Returns:
        Tuple of (column_samples_dict, rows_list)
        - column_samples_dict: {column_name: [value1, value2, ...]}
        - rows_list: [{'col1': val1, 'col2': val2, ...}, ...]
    """
    try:
        # Normalize table name to match storage format
        table_name = normalize_table_name(table_name)
        logger.debug(f"[sample_data_loader] Normalized table_name: {table_name}")
        # Use provided session or create connection from environment
        if db_session:
            connection = db_session.connection()
            rows = _fetch_rows(connection, table_name, num_rows)
            samples = _extract_column_samples(connection, table_name, num_samples)
        else:
            import os
            db_url = os.getenv(
                'DATABASE_URL',
                'postgresql://localhost/agentnomics'
            )
            engine = create_engine(db_url)
            with engine.connect() as connection:
                rows = _fetch_rows(connection, table_name, num_rows)
                samples = _extract_column_samples(connection, table_name, num_samples)

        logger.info(f"Fetched {len(samples)} column samples and {len(rows)} rows from {table_name}")
        return samples, rows

    except Exception as e:
        logger.error(f"Failed to get sample data for {table_name}: {str(e)}")
        return {}, []


def _fetch_rows(connection, table_name: str, limit: int) -> List[Dict[str, Any]]:
    """
    Fetch first N rows from table.

    Args:
        connection: SQLAlchemy connection
        table_name: Table name
        limit: Max rows to fetch

    Returns:
        List of row dictionaries
    """
    try:
        query = f'SELECT * FROM "{table_name}" LIMIT {limit}'
        result = connection.execute(text(query))
        rows = [dict(row._mapping) for row in result]
        logger.info(f"Fetched {len(rows)} rows from {table_name}")
        return rows
    except Exception as e:
        logger.warning(f"Failed to fetch rows from {table_name}: {str(e)}")
        return []


def _extract_column_samples(connection, table_name: str, num_samples: int) -> Dict[str, List[Any]]:
    """
    Extract distinct sample values per column.

    Args:
        connection: SQLAlchemy connection
        table_name: Table name
        num_samples: Number of samples per column

    Returns:
        {column_name: [sample_values]}
    """
    try:
        # Get column names first
        query = f'SELECT * FROM "{table_name}" LIMIT 0'
        result = connection.execute(text(query))
        columns = list(result.keys())

        samples = {}
        for col in columns:
            try:
                # Try to get distinct values for each column
                col_query = f'SELECT DISTINCT "{col}" FROM "{table_name}" WHERE "{col}" IS NOT NULL LIMIT {num_samples}'
                col_result = connection.execute(text(col_query))
                col_values = [row[0] for row in col_result]

                # Convert to appropriate format for display
                if col_values:
                    samples[col] = col_values
                    logger.info(f"Column '{col}': {len(col_values)} samples")

            except Exception as col_err:
                logger.warning(f"Failed to get samples for column '{col}': {str(col_err)}")
                continue

        return samples

    except Exception as e:
        logger.error(f"Failed to extract column samples from {table_name}: {str(e)}")
        return {}


def format_samples_for_prompt(column_samples: Dict[str, List[Any]]) -> str:
    """
    Format column samples for inclusion in LLM prompt.

    Args:
        column_samples: {column_name: [value1, value2, ...]}

    Returns:
        Formatted string for prompt
    """
    if not column_samples:
        return ""

    formatted = "Column Data Samples:\n"
    for col_name, values in column_samples.items():
        # Format values appropriately
        formatted_values = []
        for v in values:
            if isinstance(v, str):
                formatted_values.append(f"'{v}'")
            else:
                formatted_values.append(str(v))

        formatted += f"  • {col_name}: {', '.join(formatted_values)}\n"

    return formatted


def format_rows_for_prompt(rows: List[Dict[str, Any]], max_rows: int = 20) -> str:
    """
    Format rows as a table for inclusion in LLM prompt.

    Args:
        rows: List of row dictionaries
        max_rows: Max rows to include in formatted output

    Returns:
        Formatted table string for prompt
    """
    if not rows:
        return ""

    rows = rows[:max_rows]

    # Get column names from first row
    if not rows:
        return ""

    columns = list(rows[0].keys())

    # Build markdown table
    formatted = "Sample Data (First Rows):\n"
    formatted += "| " + " | ".join(columns) + " |\n"
    formatted += "|" + "|".join(["---"] * len(columns)) + "|\n"

    for row in rows:
        values = []
        for col in columns:
            val = row.get(col, "NULL")
            # Truncate long values
            if isinstance(val, str) and len(val) > 30:
                val = val[:27] + "..."
            values.append(str(val))
        formatted += "| " + " | ".join(values) + " |\n"

    return formatted
