"""
CSV Analyzer Module

Provides functions for analyzing CSV data to extract metadata and column information.
This is a key component of the SQL Generation System, providing schema information
for table creation and vector embeddings.
"""

import pandas as pd
import io
import re
from typing import Dict, Any, List, Tuple, Optional


def load_csv_to_dataframe(file_content: bytes, filename: str) -> pd.DataFrame:
    """
    Load CSV file content into a pandas DataFrame

    Args:
        file_content: Binary file content
        filename: Original filename for format detection

    Returns:
        pandas DataFrame
    """
    # Create in-memory file-like object
    file_obj = io.BytesIO(file_content)

    # Determine file format from extension
    if filename.lower().endswith(('.xlsx', '.xls')):
        # Excel file
        df = pd.read_excel(file_obj)
    elif filename.lower().endswith('.tsv'):
        # TSV file
        df = pd.read_csv(file_obj, sep="\t")
    else:
        # Default to CSV
        df = pd.read_csv(file_obj)

    # Clean column names - replace spaces with underscores
    df.columns = [str(col).strip().replace(' ', '_').lower() for col in df.columns]

    return df


def analyze_csv(file_content: bytes, filename: str, dataset_name: str) -> Dict[str, Any]:
    """
    Analyze CSV file to extract metadata and column type information

    Args:
        file_content: Binary file content
        filename: Original filename
        dataset_name: Unique name for the dataset

    Returns:
        Dictionary with analysis results including column types and statistics
    """
    # Load CSV into DataFrame
    df = load_csv_to_dataframe(file_content, filename)

    # Initialize analysis result
    analysis = {
        'dataset_name': dataset_name,
        'row_count': len(df),
        'column_count': len(df.columns),
        'columns': {}
    }

    # Analyze each column
    for column_name in df.columns:
        column_analysis = analyze_column(df[column_name])
        analysis['columns'][column_name] = column_analysis

        # Debug logging
        print(f"[CSV_ANALYZER] Column '{column_name}': type={column_analysis.get('data_type')}, sql_type={column_analysis.get('sql_type')}, unique_count={column_analysis.get('unique_count')}")

    print(f"[CSV_ANALYZER] Analyzed {len(analysis['columns'])} columns for dataset '{dataset_name}'")
    return analysis


def analyze_column(series: pd.Series) -> Dict[str, Any]:
    """
    Analyze a single pandas Series (column) to determine data type and statistics

    Args:
        series: Pandas Series representing a column

    Returns:
        Dictionary with column metadata
    """
    # Determine data type
    column_type = detect_column_type(series)

    # Initialize column info with basic stats
    column_info = {
        'data_type': column_type,  # Changed from 'type' to 'data_type' for consistency
        'null_count': int(series.isna().sum()),
        'null_percentage': float(series.isna().mean() * 100),
        'unique_count': int(series.nunique())
    }

    # Generate SQL type for DDL creation
    column_info['sql_type'] = generate_column_sql_type(column_info)

    # Add type-specific metadata
    if column_type in ['integer', 'decimal']:
        # Numeric column stats
        non_null = series.dropna()
        if not non_null.empty:
            column_info.update({
                'min': float(non_null.min()) if not pd.isna(non_null.min()) else None,
                'max': float(non_null.max()) if not pd.isna(non_null.max()) else None,
                'mean': float(non_null.mean()) if not pd.isna(non_null.mean()) else None,
                'median': float(non_null.median()) if not pd.isna(non_null.median()) else None,
                'std_dev': float(non_null.std()) if not pd.isna(non_null.std()) else None
            })

    elif column_type == 'categorical':
        # Categorical column stats
        value_counts = series.value_counts(dropna=True)
        if not value_counts.empty:
            # Get top 10 values and their counts
            column_info['sample_values'] = value_counts.index.tolist()[:10]
            column_info['sample_counts'] = value_counts.values.tolist()[:10]

            # Calculate total coverage of top values
            total_non_null = len(series.dropna())
            if total_non_null > 0:
                top_coverage = sum(value_counts.values[:10]) / total_non_null
                column_info['top_coverage_percentage'] = float(top_coverage * 100)

    elif column_type == 'date':
        # Date column stats
        try:
            dates = pd.to_datetime(series, errors='coerce')
            non_null_dates = dates.dropna()
            if not non_null_dates.empty:
                column_info.update({
                    'min_date': non_null_dates.min().isoformat() if not pd.isna(non_null_dates.min()) else None,
                    'max_date': non_null_dates.max().isoformat() if not pd.isna(non_null_dates.max()) else None,
                    'date_range_days': int((non_null_dates.max() - non_null_dates.min()).days)
                    if not pd.isna(non_null_dates.min()) and not pd.isna(non_null_dates.max()) else None
                })
        except Exception as e:
            # In case of any error, we'll just skip the date-specific stats
            pass

    elif column_type == 'text':
        # Text column stats
        non_null = series.dropna().astype(str)
        if not non_null.empty:
            # Calculate length statistics
            lengths = non_null.str.len()
            column_info.update({
                'min_length': int(lengths.min()) if not pd.isna(lengths.min()) else 0,
                'max_length': int(lengths.max()) if not pd.isna(lengths.max()) else 0,
                'mean_length': float(lengths.mean()) if not pd.isna(lengths.mean()) else 0,
                'sample_values': non_null.sample(min(5, len(non_null))).tolist()
            })

    return column_info


def detect_column_type(series: pd.Series) -> str:
    """
    Determine the data type of a column based on its content

    Args:
        series: Pandas Series representing a column

    Returns:
        String representing the detected type:
        - 'integer': Whole numbers
        - 'decimal': Floating point numbers
        - 'date': Date/time values (full dates)
        - 'partial_date': Partial dates like YYYY-MM (stored as string)
        - 'boolean': True/False values
        - 'categorical': Low-cardinality text values
        - 'text': High-cardinality text values
    """
    # Drop NaN values for type detection
    non_null_series = series.dropna()
    if non_null_series.empty:
        return 'unknown'

    # Check if numeric first (before date detection)
    if pd.api.types.is_numeric_dtype(non_null_series):
        # Check if all values are integers
        try:
            if all(float(x).is_integer() for x in non_null_series):
                return 'integer'
            return 'decimal'
        except:
            # In case of any conversion errors
            return 'decimal'

    # For non-numeric data, check for boolean values first
    bool_values = {'true', 'false', 'yes', 'no', 'y', 'n', 't', 'f', '1', '0', 1, 0, True, False}
    if set(str(v).lower() for v in non_null_series.unique()) <= bool_values:
        return 'boolean'

    # Try date parsing only for string data that looks like dates
    # Only check if values look like dates (contain common date separators)
    string_series = non_null_series.astype(str)
    has_date_pattern = any(
        any(sep in str(val) for sep in ['-', '/', '.']) and
        any(char.isdigit() for char in str(val))
        for val in string_series.head(10)  # Check only first 10 values
    )

    if has_date_pattern:
        try:
            # Check if values are full dates vs partial dates (like YYYY-MM)
            sample_size = min(100, len(string_series))
            full_date_count = 0
            partial_date_count = 0

            for val in string_series.head(sample_size):
                val_str = str(val).strip()

                # Check for partial date formats that should remain strings
                if re.match(r'^\d{4}[-/]\d{2}$', val_str) or re.match(r'^\d{4}$', val_str):
                    partial_date_count += 1
                else:
                    try:
                        pd.to_datetime(val_str, errors='raise')
                        full_date_count += 1
                    except Exception:
                        pass

            total_date_like = full_date_count + partial_date_count
            if total_date_like > 0 and (total_date_like / sample_size >= 0.8):
                if partial_date_count > 0 and partial_date_count >= full_date_count:
                    return 'partial_date'
                elif full_date_count > 0:
                    return 'date'
                else:
                    return 'partial_date'
        except Exception:
            pass

    # Check if categorical (low cardinality text)
    unique_ratio = non_null_series.nunique() / len(non_null_series)
    unique_count = non_null_series.nunique()
    total_rows = len(non_null_series)

    # Improved categorical detection with size-aware logic:
    # For small datasets (< 100 rows), be more lenient
    # For larger datasets, use stricter thresholds

    if total_rows < 100:
        # Small dataset: more lenient thresholds
        if unique_ratio <= 0.75 and unique_count <= 20:  # Up to 75% uniqueness for small datasets
            return 'categorical'
    else:
        # Larger dataset: stricter thresholds
        if unique_ratio < 0.01 or (unique_ratio < 0.02 and unique_count >= 2) or (unique_ratio < 0.10 and unique_count <= 50):
            return 'categorical'

    # Default to text for everything else
    return 'text'


def get_column_sample_values(df: pd.DataFrame, column_name: str, max_samples: int = 10) -> List[Any]:
    """
    Get sample values from a column for documentation

    Args:
        df: Pandas DataFrame
        column_name: Column to sample
        max_samples: Maximum number of samples to return

    Returns:
        List of sample values
    """
    column = df[column_name].dropna()
    if column.empty:
        return []

    # Get most frequent values first
    value_counts = column.value_counts().head(max_samples)
    return value_counts.index.tolist()


def generate_column_sql_type(column_info: Dict[str, Any]) -> str:
    """
    Generate SQL data type for a column based on its analysis

    Args:
        column_info: Column analysis dictionary

    Returns:
        SQL data type string
    """
    col_type = column_info['data_type']

    if col_type == 'integer':
        return 'INTEGER'
    elif col_type == 'decimal':
        return 'NUMERIC'
    elif col_type == 'date':
        return 'TIMESTAMP'
    elif col_type == 'partial_date':
        return 'VARCHAR(20)'
    elif col_type == 'boolean':
        return 'BOOLEAN'
    elif col_type == 'categorical':
        # Use VARCHAR with a length based on the longest value
        max_length = 255  # Default
        if 'max_length' in column_info:
            max_length = min(max(column_info['max_length'] * 2, 50), 1000)
        return f'VARCHAR({max_length})'
    elif col_type == 'text':
        # Check if we need TEXT or VARCHAR
        if column_info.get('max_length', 0) > 1000:
            return 'TEXT'
        else:
            # Use VARCHAR with a reasonable length
            max_length = min(max(column_info.get('max_length', 100) * 2, 255), 1000)
            return f'VARCHAR({max_length})'
    else:
        # Default fallback
        return 'TEXT'


def sanitize_column_name(name: str) -> str:
    """
    Sanitize column name for SQL compatibility

    Args:
        name: Original column name

    Returns:
        Sanitized column name
    """
    # Replace spaces and special chars with underscores
    sanitized = ''.join(c if c.isalnum() else '_' for c in name)

    # Ensure name starts with a letter or underscore
    if not sanitized[0].isalpha() and sanitized[0] != '_':
        sanitized = 'col_' + sanitized

    # Ensure name is not a reserved SQL keyword
    # This is a minimal list - expand as needed
    reserved_keywords = {
        'select', 'from', 'where', 'join', 'order', 'group', 'by', 'having',
        'limit', 'offset', 'insert', 'update', 'delete', 'create', 'alter',
        'drop', 'table', 'index', 'view', 'column', 'database', 'schema',
        'user', 'password', 'transaction', 'commit', 'rollback', 'grant',
        'revoke', 'check', 'constraint', 'foreign', 'primary', 'key', 'unique',
        'default', 'null', 'not', 'and', 'or', 'in', 'between', 'like', 'is',
        'as', 'case', 'when', 'then', 'else', 'end', 'exists', 'any', 'all'
    }

    if sanitized.lower() in reserved_keywords:
        sanitized += '_col'

    return sanitized.lower()


def normalize_table_name(table_name: str) -> str:
    """
    Normalize table names to match storage format.

    Converts mixed-case table names to the standard storage format:
    - Removes "data_" prefix if present (case-insensitive)
    - Applies lowercase + sanitization via sanitize_column_name()
    - Adds "data_" prefix back

    Idempotent: normalize(normalize(x)) == normalize(x)

    Args:
        table_name: Table name (e.g., "Qamariah_4Week_Sales" or "data_qamariah_4week_sales")

    Returns:
        Normalized table name in format: "data_{lowercase_sanitized_name}"

    Raises:
        ValueError: If table_name is empty or None
    """
    if not table_name:
        raise ValueError("table_name cannot be empty")

    base = table_name.lower()
    if base.startswith("data_"):
        base = base[5:]

    sanitized = sanitize_column_name(base)

    return f"data_{sanitized}"
