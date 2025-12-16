"""
Metadata Document Generation

This module generates structured document objects for vector storage,
enabling semantic retrieval for SQL generation. These documents include
schema information, column descriptions, and data statistics.
"""

from typing import Dict, Any, List
import json


def create_schema_document(analysis: Dict[str, Any], dataset_name: str) -> Dict[str, Any]:
    """
    Create a schema document from analysis results

    Args:
        analysis: Column analysis dictionary
        dataset_name: Dataset name

    Returns:
        Document object ready for vector storage
    """
    # Create natural language description of the table
    content = f"The {dataset_name} table contains {analysis['row_count']} rows and {analysis['column_count']} columns.\n\n"
    content += "Table columns:\n\n"

    # Add column information
    for col_name, col_info in analysis['columns'].items():
        content += f"- {col_name} ({col_info['data_type']})"

        # Add type-specific details
        if col_info['data_type'] == 'categorical':
            content += f": Has {col_info['unique_count']} distinct values"
            if 'sample_values' in col_info and col_info['sample_values']:
                values = [str(v) for v in col_info['sample_values'][:5]]
                content += f", including {', '.join(values)}"

        elif col_info['data_type'] in ['integer', 'decimal']:
            # Add range information for numeric columns
            if 'min' in col_info and 'max' in col_info:
                content += f": Range from {col_info['min']} to {col_info['max']}"
            if 'mean' in col_info:
                content += f", average: {col_info['mean']:.2f}"

        elif col_info['data_type'] == 'date':
            # Add date range for date columns
            if 'min_date' in col_info and 'max_date' in col_info:
                content += f": Dates from {col_info['min_date']} to {col_info['max_date']}"

        # Add null information
        if 'null_count' in col_info and col_info['null_count'] > 0:
            null_pct = col_info.get('null_percentage', 0)
            content += f" ({null_pct:.1f}% null values)"

        content += "\n"

    # Return document in format expected by vector store
    return {
        'text': content,
        'metadata': {
            'doc_type': 'schema',
            'dataset': dataset_name,
            'row_count': analysis['row_count'],
            'column_count': analysis['column_count']
        }
    }


def create_column_documents(analysis: Dict[str, Any], dataset_name: str) -> List[Dict[str, Any]]:
    """
    Create individual column documents for fine-grained retrieval

    Args:
        analysis: Column analysis dictionary
        dataset_name: Dataset name

    Returns:
        List of document objects for vector storage
    """
    documents = []

    # Create a document for each column
    for col_name, col_info in analysis['columns'].items():
        # Start with basic column info
        content = f"Column '{col_name}' in the {dataset_name} table:\n"
        content += f"- Data type: {col_info['data_type']}\n"
        content += f"- Contains {col_info['null_count']} null values ({col_info.get('null_percentage', 0):.1f}%)\n"
        content += f"- Has {col_info['unique_count']} distinct values\n"

        # Add type-specific details
        if col_info['data_type'] in ['integer', 'decimal']:
            if 'min' in col_info:
                content += f"- Minimum value: {col_info['min']}\n"
            if 'max' in col_info:
                content += f"- Maximum value: {col_info['max']}\n"
            if 'mean' in col_info:
                content += f"- Average value: {col_info['mean']:.2f}\n"
            if 'median' in col_info:
                content += f"- Median value: {col_info['median']}\n"
            if 'std_dev' in col_info:
                content += f"- Standard deviation: {col_info['std_dev']:.2f}\n"

        elif col_info['data_type'] == 'categorical':
            if 'sample_values' in col_info and col_info['sample_values']:
                values = [str(v) for v in col_info['sample_values']]
                counts = col_info.get('sample_counts', [])

                content += "- Common values:\n"
                for i, value in enumerate(values):
                    if i < len(counts):
                        content += f"  - {value}: {counts[i]} occurrences\n"
                    else:
                        content += f"  - {value}\n"

                if 'top_coverage_percentage' in col_info:
                    content += f"- Top {len(values)} values cover {col_info['top_coverage_percentage']:.1f}% of data\n"

        elif col_info['data_type'] == 'text':
            if 'min_length' in col_info and 'max_length' in col_info:
                content += f"- Text length: {col_info['min_length']} to {col_info['max_length']} characters\n"
            if 'mean_length' in col_info:
                content += f"- Average length: {col_info['mean_length']:.1f} characters\n"
            if 'sample_values' in col_info and col_info['sample_values']:
                content += "- Sample values:\n"
                for value in col_info['sample_values'][:3]:  # Limit to 3 examples
                    content += f"  - {value}\n"

        elif col_info['data_type'] == 'date':
            if 'min_date' in col_info:
                content += f"- Earliest date: {col_info['min_date']}\n"
            if 'max_date' in col_info:
                content += f"- Latest date: {col_info['max_date']}\n"
            if 'date_range_days' in col_info:
                content += f"- Date range: {col_info['date_range_days']} days\n"

        # Add SQL type information
        from .csv_analyzer import generate_column_sql_type
        sql_type = generate_column_sql_type(col_info)
        content += f"- SQL data type: {sql_type}\n"

        # Create document
        documents.append({
            'text': content,
            'metadata': {
                'doc_type': 'column_metadata',
                'dataset': dataset_name,
                'column': col_name,
                'column_type': col_info['data_type']
            }
        })

    return documents


def create_table_summary_document(analysis: Dict[str, Any], dataset_name: str, table_name: str) -> Dict[str, Any]:
    """
    Create a SQL-oriented summary document for the table

    Args:
        analysis: Column analysis dictionary
        dataset_name: Dataset name
        table_name: SQL table name

    Returns:
        Document object for vector storage
    """
    # Create SQL-specific documentation
    content = f"SQL TABLE: {table_name}\n\n"
    content += f"This table stores data from the {dataset_name} dataset.\n"
    content += f"It contains {analysis['row_count']} rows and {analysis['column_count']} columns.\n\n"

    # SQL schema
    content += "SQL Schema:\n```sql\nCREATE TABLE " + table_name + " (\n"
    content += "  _row_id SERIAL PRIMARY KEY,\n"
    content += "  _dataset_id INTEGER,\n"
    content += "  _imported_at TIMESTAMP,\n"

    # Add column definitions
    for col_name, col_info in analysis['columns'].items():
        from .csv_analyzer import generate_column_sql_type, sanitize_column_name
        sql_type = generate_column_sql_type(col_info)
        safe_name = sanitize_column_name(col_name)

        nullable = "NULL" if col_info.get('null_count', 0) > 0 else "NOT NULL"
        content += f"  {safe_name} {sql_type} {nullable}"

        # Add comma if not the last column
        if col_name != list(analysis['columns'].keys())[-1]:
            content += ","
        content += "\n"

    content += ");\n```\n\n"

    # Add query examples
    content += "Example Queries:\n\n"
    content += f"1. Select all data: `SELECT * FROM {table_name};`\n"

    # Get a sample numeric column for aggregation examples
    num_cols = [col for col, info in analysis['columns'].items()
                if info['data_type'] in ['integer', 'decimal']]
    if num_cols:
        sample_num_col = sanitize_column_name(num_cols[0])
        content += f"2. Get statistics: `SELECT MIN({sample_num_col}), MAX({sample_num_col}), AVG({sample_num_col}) FROM {table_name};`\n"

    # Get a sample categorical column for grouping examples
    cat_cols = [col for col, info in analysis['columns'].items()
                if info['data_type'] in ['categorical']]
    if cat_cols:
        sample_cat_col = sanitize_column_name(cat_cols[0])
        content += f"3. Group by example: `SELECT {sample_cat_col}, COUNT(*) FROM {table_name} GROUP BY {sample_cat_col};`\n"

    return {
        'text': content,
        'metadata': {
            'doc_type': 'sql_summary',
            'dataset': dataset_name,
            'table_name': table_name,
            'row_count': analysis['row_count'],
            'column_count': analysis['column_count']
        }
    }


def create_value_catalog_document(analysis: Dict[str, Any], dataset_name: str) -> Dict[str, Any]:
    """
    Create a document with catalog of all categorical values

    Args:
        analysis: Column analysis dictionary
        dataset_name: Dataset name

    Returns:
        Document object for vector storage
    """
    # Focus only on categorical columns
    categorical_cols = {col_name: info for col_name, info in analysis['columns'].items()
                        if info['data_type'] == 'categorical' and 'sample_values' in info}

    if not categorical_cols:
        return None

    content = f"Value catalog for {dataset_name} dataset:\n\n"

    # Add values for each categorical column
    for col_name, col_info in categorical_cols.items():
        content += f"Column '{col_name}':\n"
        if 'sample_values' in col_info and col_info['sample_values']:
            values = [str(v) for v in col_info['sample_values']]
            content += f"- Values: {', '.join(values)}\n"

    return {
        'text': content,
        'metadata': {
            'doc_type': 'value_catalog',
            'dataset': dataset_name
        }
    }


def create_all_documents(analysis: Dict[str, Any], dataset_name: str, table_name: str) -> List[Dict[str, Any]]:
    """
    Create all document types for a dataset

    Args:
        analysis: Column analysis dictionary
        dataset_name: Dataset name
        table_name: SQL table name

    Returns:
        List of all document objects
    """
    documents = []

    # Schema document
    schema_doc = create_schema_document(analysis, dataset_name)
    documents.append(schema_doc)

    # Column documents
    column_docs = create_column_documents(analysis, dataset_name)
    documents.extend(column_docs)

    # SQL summary document
    sql_doc = create_table_summary_document(analysis, dataset_name, table_name)
    documents.append(sql_doc)

    # Value catalog
    value_catalog = create_value_catalog_document(analysis, dataset_name)
    if value_catalog:
        documents.append(value_catalog)

    return documents