"""
Schema Utilities Module

Provides utility functions for schema visualization, query generation, and
schema information that can be used by both the test interface and the main
ingestion pipeline.
"""

from typing import Dict, Any, List, Tuple, Optional
from .csv_analyzer import sanitize_column_name


def generate_ddl_for_display(dataset_info: Dict[str, Any]) -> str:
    """
    Generate a DDL statement for display purposes showing the actual table structure
    that will be created for SQL queries.

    This function creates a user-friendly DDL that matches what the ingestion
    pipeline actually creates in PostgreSQL.

    Args:
        dataset_info: Dataset information including column_analysis and metadata

    Returns:
        String containing the formatted DDL statement
    """
    dataset_name = dataset_info.get('dataset_name', 'unknown')
    column_analysis = dataset_info.get('column_analysis', {})

    # Get the columns dictionary - should be direct from CSV analyzer
    columns_dict = column_analysis.get('columns', {})

    table_name = dataset_info.get('db_table_name') or f"data_{sanitize_column_name(dataset_name)}"

    # Start building DDL
    ddl_lines = [f"CREATE TABLE {table_name} ("]

    # Add metadata columns (these are automatically added by the system)
    metadata_columns = [
        "    _row_id SERIAL PRIMARY KEY",
        "    _dataset_id INTEGER",
        "    _imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP"
    ]

    # Add data columns from analysis
    data_columns = []
    for col_name, analysis in columns_dict.items():
        sql_type = analysis.get('sql_type', 'TEXT')
        # Sanitize column name for SQL compatibility
        sanitized_name = sanitize_column_name(col_name)
        data_columns.append(f"    {sanitized_name} {sql_type}")

    # Combine all columns
    all_columns = metadata_columns + data_columns
    ddl_lines.extend([",\n".join(all_columns)])
    ddl_lines.append(");")

    return "\n".join(ddl_lines)


def generate_sample_queries(dataset_info: Dict[str, Any]) -> str:
    """
    Generate sample SQL queries for a dataset to help users understand
    how to query the created table.

    Args:
        dataset_info: Dataset information including column_analysis and metadata

    Returns:
        String containing formatted sample queries
    """
    dataset_name = dataset_info.get('dataset_name', 'unknown')
    column_analysis = dataset_info.get('column_analysis', {})

    # Get the columns dictionary - should be direct from CSV analyzer
    columns_dict = column_analysis.get('columns', {})

    table_name = dataset_info.get('db_table_name') or f"data_{sanitize_column_name(dataset_name)}"

    queries = []

    # Basic SELECT
    queries.append(f"""-- Basic data selection
SELECT * FROM {table_name}
LIMIT 10;""")

    # Row count
    queries.append(f"""-- Get total row count
SELECT COUNT(*) FROM {table_name};""")

    # Find a numeric column for aggregation examples
    numeric_col = None
    for col_name, analysis in columns_dict.items():
        data_type = analysis.get('data_type', '').lower()
        if data_type in ['integer', 'decimal', 'numeric', 'float']:
            numeric_col = sanitize_column_name(col_name)
            break

    if numeric_col:
        queries.append(f"""-- Numeric analysis
SELECT
    MIN({numeric_col}) as min_value,
    MAX({numeric_col}) as max_value,
    AVG({numeric_col}) as avg_value
FROM {table_name};""")

    # Find a text/categorical column for filtering examples
    text_col = None
    for col_name, analysis in columns_dict.items():
        data_type = analysis.get('data_type', '').lower()
        if data_type in ['text', 'string', 'categorical']:
            text_col = sanitize_column_name(col_name)
            break

    if text_col:
        queries.append(f"""-- Text filtering and grouping
SELECT {text_col}, COUNT(*) as count
FROM {table_name}
GROUP BY {text_col}
ORDER BY count DESC
LIMIT 5;""")

    # Metadata queries
    queries.append(f"""-- Query with metadata filters
SELECT *
FROM {table_name}
WHERE _imported_at >= CURRENT_DATE - INTERVAL '7 days'
ORDER BY _row_id;""")

    # Advanced query combining data and metadata
    if numeric_col and text_col:
        queries.append(f"""-- Advanced analysis combining data and metadata
SELECT
    {text_col},
    COUNT(*) as record_count,
    AVG({numeric_col}) as avg_{numeric_col},
    MIN(_imported_at) as first_import,
    MAX(_imported_at) as last_import
FROM {table_name}
GROUP BY {text_col}
HAVING COUNT(*) > 1
ORDER BY avg_{numeric_col} DESC;""")

    return "\n\n".join(queries)


def get_table_info_summary(dataset_info: Dict[str, Any]) -> Dict[str, Any]:
    """
    Generate a summary of table information for display purposes.

    Args:
        dataset_info: Dataset information including column_analysis and metadata

    Returns:
        Dictionary with table summary information
    """
    dataset_name = dataset_info.get('dataset_name', 'unknown')
    column_analysis = dataset_info.get('column_analysis', {})

    # Get the columns dictionary - should be direct from CSV analyzer
    columns_dict = column_analysis.get('columns', {})

    table_name = dataset_info.get('db_table_name') or f"data_{sanitize_column_name(dataset_name)}"

    # Count column types
    type_counts = {}
    for col_name, analysis in columns_dict.items():
        data_type = analysis.get('data_type', 'unknown')
        type_counts[data_type] = type_counts.get(data_type, 0) + 1

    return {
        'table_name': table_name,
        'database': 'PostgreSQL',
        'total_rows': dataset_info.get('row_count', 0),
        'data_columns': len(columns_dict),
        'metadata_columns': 3,  # _row_id, _dataset_id, _imported_at
        'total_columns': len(columns_dict) + 3,
        'storage_type': 'PostgreSQL + pgvector embeddings',
        'column_types': type_counts,
        'dataset_id': dataset_info.get('id'),
        'status': dataset_info.get('status', 'unknown'),
        'processed_at': dataset_info.get('processed_at'),
        'vector_collection': dataset_info.get('vector_collection_name')
    }


def get_column_details_for_display(column_analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Format column analysis data for display in the interface.

    Args:
        column_analysis: Raw column analysis from the ingestion process

    Returns:
        List of column information dictionaries formatted for display
    """
    columns = []

    # Get the columns dictionary - should be direct from CSV analyzer
    columns_dict = column_analysis.get('columns', {})

    for col_name, analysis in columns_dict.items():
        # CSV analyzer stores stats directly in the analysis, not in a 'statistics' sub-object
        column_info = {
            'column_name': col_name,
            'sanitized_name': sanitize_column_name(col_name),
            'data_type': analysis.get('data_type', 'unknown'),
            'sql_type': analysis.get('sql_type', 'TEXT'),
            'unique_count': analysis.get('unique_count', 'N/A'),
            'null_count': analysis.get('null_count', 0),
            'null_percentage': analysis.get('null_percentage', 0),
            'sample_values': analysis.get('sample_values', [])
        }

        # Add type-specific information (stored directly in analysis by CSV analyzer)
        if analysis.get('data_type') in ['integer', 'decimal', 'numeric', 'float']:
            column_info.update({
                'min_value': analysis.get('min'),
                'max_value': analysis.get('max'),
                'mean_value': analysis.get('mean'),
                'std_dev': analysis.get('std_dev')
            })
        elif analysis.get('data_type') in ['text', 'string']:
            column_info.update({
                'min_length': analysis.get('min_length'),
                'max_length': analysis.get('max_length'),
                'mean_length': analysis.get('mean_length')
            })
        elif analysis.get('data_type') == 'date':
            column_info.update({
                'min_date': analysis.get('min_date'),
                'max_date': analysis.get('max_date'),
                'date_range_days': analysis.get('date_range_days')
            })

        columns.append(column_info)

    return columns


def validate_dataset_for_querying(dataset_info: Dict[str, Any]) -> Tuple[bool, List[str]]:
    """
    Validate that a dataset is ready for SQL querying.

    Args:
        dataset_info: Dataset information

    Returns:
        Tuple of (is_valid, list_of_issues)
    """
    issues = []

    # Check basic requirements
    if not dataset_info.get('dataset_name'):
        issues.append("Dataset name is missing")

    if not dataset_info.get('column_analysis'):
        issues.append("Column analysis is missing")

    if dataset_info.get('status') != 'ready':
        issues.append(f"Dataset status is '{dataset_info.get('status')}', expected 'ready'")

    if dataset_info.get('row_count', 0) == 0:
        issues.append("Dataset has no rows")

    column_analysis = dataset_info.get('column_analysis', {})
    # Get the columns dictionary - should be direct from CSV analyzer
    columns_dict = column_analysis.get('columns', {})
    if len(columns_dict) == 0:
        issues.append("Dataset has no columns")

    # Check for table name
    if not dataset_info.get('db_table_name'):
        # Try to generate one
        try:
            table_name = f"data_{sanitize_column_name(dataset_info['dataset_name'])}"
            if not table_name:
                issues.append("Cannot generate valid table name")
        except Exception:
            issues.append("Cannot generate valid table name")

    return len(issues) == 0, issues


def get_query_ready_info(dataset_info: Dict[str, Any]) -> Dict[str, Any]:
    """
    Get all information needed for the user to start querying the dataset.

    Args:
        dataset_info: Dataset information

    Returns:
        Dictionary with query-ready information
    """
    is_valid, issues = validate_dataset_for_querying(dataset_info)

    result = {
        'is_ready': is_valid,
        'issues': issues,
        'table_info': get_table_info_summary(dataset_info),
        'ddl': generate_ddl_for_display(dataset_info) if is_valid else None,
        'sample_queries': generate_sample_queries(dataset_info) if is_valid else None,
        'columns': get_column_details_for_display(dataset_info.get('column_analysis', {})) if is_valid else []
    }

    return result


def get_cardinality_analysis(dataset_info: Dict[str, Any]) -> Dict[str, Any]:
    """
    Get cardinality analysis for a dataset showing which columns are vectorized.

    Args:
        dataset_info: Dataset information with column analysis

    Returns:
        Dictionary with cardinality information for each column
    """
    from .value_vectorizer import detect_medium_cardinality_columns

    cardinality_analysis = detect_medium_cardinality_columns(dataset_info)

    # Count selected vs not selected
    selected_count = sum(1 for col in cardinality_analysis.values() if col['selected'])
    total_count = len(cardinality_analysis)

    return {
        'total_columns': total_count,
        'vectorized_columns': selected_count,
        'non_vectorized_columns': total_count - selected_count,
        'columns': cardinality_analysis
    }


def format_vectorization_for_display(vectorized_columns: Dict[str, Any], cardinality_analysis: Dict[str, Any]) -> List[Dict[str, Any]]:
    """
    Format vectorization data for display in the UI.

    Args:
        vectorized_columns: Info from database about stored vectors
        cardinality_analysis: Cardinality detection results

    Returns:
        Formatted list of vectorized column info
    """
    formatted = []

    for col_name, info in cardinality_analysis.items():
        col_data = {
            'column_name': col_name,
            'data_type': info['data_type'],
            'selected': info['selected'],
            'reason': info['reason'],
            'unique_count': info['unique_count'],
            'uniqueness_percentage': info['uniqueness_percentage'],
            'sample_values': info['sample_values'],
            'vectorized_count': 0
        }

        # Add stored vector info if available
        if col_name in vectorized_columns:
            col_data['vectorized_count'] = vectorized_columns[col_name].get('unique_vectorized_values', 0)
            col_data['total_occurrences'] = vectorized_columns[col_name].get('total_occurrences', 0)
            col_data['avg_frequency'] = vectorized_columns[col_name].get('avg_frequency', 0)

        formatted.append(col_data)

    return formatted