"""
Table Generator Module

Provides functions to generate SQL tables dynamically based on CSV analysis.
This module handles:
- SQL table schema generation
- Data type mapping
- SQL table creation
- Data import from pandas to SQL
"""

import pandas as pd
from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, Text, Table, MetaData
from sqlalchemy.sql import text
from sqlalchemy.types import TypeEngine
from typing import Dict, Any, List, Tuple, Optional

# Import the column analysis functions
from .csv_analyzer import generate_column_sql_type, sanitize_column_name


def generate_table_schema(analysis: Dict[str, Any]) -> Tuple[str, str]:
    """
    Generate SQL DDL statement to create a table based on column analysis

    Args:
        analysis: Column analysis from analyze_csv()

    Returns:
        Tuple of (SQL DDL statement, table_name)
    """
    # Generate safe table name from dataset name
    table_name = f"data_{sanitize_column_name(analysis['dataset_name'])}"

    # Start building column definitions
    columns = []

    # Add primary key
    columns.append("_row_id SERIAL PRIMARY KEY")
    columns.append("_dataset_id INTEGER REFERENCES uploaded_files(id)")
    columns.append("_imported_at TIMESTAMP DEFAULT NOW()")

    # Add analyzed columns with appropriate types
    for col_name, col_info in analysis['columns'].items():
        # Get SQL type for the column
        sql_type = generate_column_sql_type(col_info)

        # Sanitize column name for SQL
        safe_col_name = sanitize_column_name(col_name)

        # Build column definition
        nullable = "" if col_info['null_count'] > 0 else " NOT NULL"
        columns.append(f"{safe_col_name} {sql_type}{nullable}")

    # Create the SQL statement
    sql = f"CREATE TABLE {table_name} (\n  "
    sql += ",\n  ".join(columns)
    sql += "\n);"

    return sql, table_name


def map_type_to_sqlalchemy(column_type: str) -> TypeEngine:
    """
    Map detected column type to SQLAlchemy type

    Args:
        column_type: Detected column type string

    Returns:
        SQLAlchemy type object
    """
    from sqlalchemy import String, Integer, Float, Boolean, DateTime, Text

    type_mapping = {
        'integer': Integer,
        'decimal': Float,
        'text': Text,
        'date': DateTime,
        'partial_date': String(20),  # Partial dates stored as strings
        'boolean': Boolean,
        'categorical': String(255),
        'unknown': Text
    }

    return type_mapping.get(column_type, Text)


def create_table_and_import_data(df: pd.DataFrame,
                                 table_name: str,
                                 dataset_id: int,
                                 analysis: Dict[str, Any],
                                 engine) -> int:
    """
    Create a table and import data from DataFrame

    Args:
        df: Pandas DataFrame with data
        table_name: Name of the table to create
        dataset_id: ID of the uploaded_files record
        analysis: Column analysis dictionary
        engine: SQLAlchemy engine

    Returns:
        Number of rows imported
    """
    # Add dataset ID column
    df['_dataset_id'] = dataset_id

    # Generate SQLAlchemy types for each column
    dtype_dict = {}
    for col_name in df.columns:
        if col_name == '_dataset_id':
            dtype_dict[col_name] = Integer
        elif col_name in analysis.get('columns', {}):
            col_info = analysis['columns'][col_name]
            dtype_dict[col_name] = map_type_to_sqlalchemy(col_info['data_type'])

    # Import data using to_sql (handles table creation)
    df.to_sql(
        name=table_name,
        con=engine,
        if_exists='replace',  # Replace if table exists
        index=True,
        index_label='_row_id',
        dtype=dtype_dict
    )

    # Add timestamp column after creation (not directly supported by to_sql)
    with engine.connect() as connection:
        connection.execute(text(f"ALTER TABLE {table_name} ADD COLUMN _imported_at TIMESTAMP DEFAULT NOW()"))
        connection.commit()

    return len(df)


def create_table_with_ddl(engine, sql_ddl: str) -> bool:
    """
    Create a table using a DDL statement

    Args:
        engine: SQLAlchemy engine
        sql_ddl: SQL DDL statement

    Returns:
        True if successful, False otherwise
    """
    try:
        with engine.connect() as connection:
            connection.execute(text(sql_ddl))
            connection.commit()
        return True
    except Exception as e:
        print(f"Error creating table: {e}")
        return False


def import_data_to_table(df: pd.DataFrame, table_name: str, dataset_id: int, engine) -> int:
    """
    Import data to an existing table

    Args:
        df: Pandas DataFrame with data
        table_name: Name of the table
        dataset_id: ID of the uploaded_files record
        engine: SQLAlchemy engine

    Returns:
        Number of rows imported
    """
    # Add dataset ID column
    df['_dataset_id'] = dataset_id

    # Import data
    df.to_sql(
        name=table_name,
        con=engine,
        if_exists='append',  # Append to existing table
        index=False          # Don't include DataFrame index
    )

    return len(df)


def get_sqlalchemy_schema(analysis: Dict[str, Any]) -> Dict[str, TypeEngine]:
    """
    Generate SQLAlchemy schema from analysis results

    Args:
        analysis: Column analysis dictionary

    Returns:
        Dictionary mapping column names to SQLAlchemy types
    """
    schema = {}
    for col_name, col_info in analysis['columns'].items():
        safe_name = sanitize_column_name(col_name)
        col_type = col_info['data_type']
        schema[safe_name] = map_type_to_sqlalchemy(col_type)

    return schema
