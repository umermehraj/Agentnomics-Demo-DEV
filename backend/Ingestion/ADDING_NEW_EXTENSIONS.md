# Adding New Extensions to the Ingestion System

This guide explains how to create a new data source extension for the modular ingestion pipeline.

## Architecture Overview

The ingestion system uses three core components:

1. **DataSourceExtension** (base class) - Defines the interface all extensions must implement
2. **IngestibleDataset** - Standardized format for representing tabular data
3. **IngestionCore** - Database layer that creates tables and inserts data

Each extension is responsible for:
- **Extract**: Getting raw data from its source system
- **Transform**: Converting raw data to `IngestibleDataset` format
- **Validate**: Checking configuration/connection viability

## Step-by-Step: Creating a New Extension

### 1. Create Extension File

Create a new Python file in `/backend/Ingestion/` named `{source_name}_extension.py`

Example: `database_extension.py`, `sap_extension.py`, `api_extension.py`

### 2. Inherit from DataSourceExtension

Your class must inherit from `DataSourceExtension` and implement three abstract methods:

```python
from .extension_base import DataSourceExtension
from .dataset_format import IngestibleDataset

class YourExtension(DataSourceExtension):
    """
    One-line description of what this extension does.

    Configuration example:
    {
        "key1": "value1",
        "key2": "value2"
    }
    """

    def __init__(self, **config):
        """
        Initialize with configuration parameters.

        Args:
            **config: Extension-specific configuration dict
        """
        self.config = config
        self._data = None  # Store intermediate data as needed

    def validate(self) -> bool:
        """
        Validate configuration and connection.

        Should be fast and lightweight (no full data scans).
        - Check required config keys exist
        - Verify credentials/permissions if applicable
        - Test connection to external system

        Returns:
            True if valid, False otherwise
        """
        # Example: check for required keys
        required_keys = ["key1", "key2"]
        if not all(k in self.config for k in required_keys):
            return False

        # Example: test connection
        try:
            # Your connection test here
            pass
        except Exception as e:
            print(f"Validation failed: {e}")
            return False

        return True

    def extract(self):
        """
        Pull raw data from the source system.

        This method should populate internal state
        (e.g., self._data with raw records).

        Do NOT return anything - just populate internal state.
        """
        try:
            # Connect to your data source
            # Fetch all raw data
            # Store in self._data (e.g., list of dicts, DataFrame, etc.)
            self._data = [...]
        except Exception as e:
            raise RuntimeError(f"Extraction failed: {e}")

    def transform(self) -> IngestibleDataset:
        """
        Transform raw data into IngestibleDataset format.

        Returns:
            IngestibleDataset with:
            - table_name: str (Postgres table name)
            - schema: dict (column_name -> postgres_type)
            - rows: list of dicts (column_name -> value)

        PostgreSQL types:
            - TEXT (string)
            - INTEGER (int)
            - DOUBLE PRECISION (float)
            - BOOLEAN (bool)
            - TIMESTAMP (datetime)
            - DATE (date only)
            - JSONB (nested objects)
        """
        if self._data is None:
            raise RuntimeError("transform() called before extract()")

        # Build schema by inferring types from data
        schema = {}
        if self._data:
            first_row = self._data[0]
            for column, value in first_row.items():
                schema[column] = self._infer_postgres_type(value)

        # Return standardized dataset
        return IngestibleDataset(
            table_name="your_table_name",
            schema=schema,
            rows=self._data
        )

    @staticmethod
    def _infer_postgres_type(value) -> str:
        """Helper to map Python types to Postgres types"""
        if value is None:
            return "TEXT"  # Default for None
        if isinstance(value, bool):
            return "BOOLEAN"
        if isinstance(value, int):
            return "INTEGER"
        if isinstance(value, float):
            return "DOUBLE PRECISION"
        # Add more type mappings as needed
        return "TEXT"
```

### 3. Example: Complete Minimal Extension

Here's a complete minimal extension (Database connection):

```python
# backend/Ingestion/database_extension.py

import psycopg2
from .extension_base import DataSourceExtension
from .dataset_format import IngestibleDataset


class DatabaseExtension(DataSourceExtension):
    """
    Connect to external PostgreSQL/MySQL database and extract tables.

    Configuration:
    {
        "connection_string": "postgresql://user:pass@host:5432/db",
        "table_name": "source_table",
        "limit": 10000  # Optional: max rows
    }
    """

    def __init__(self, **config):
        self.config = config
        self._rows = None
        self._column_names = None

    def validate(self) -> bool:
        required_keys = ["connection_string", "table_name"]
        if not all(k in self.config for k in required_keys):
            return False

        try:
            conn = psycopg2.connect(self.config["connection_string"])
            conn.close()
            return True
        except Exception as e:
            print(f"DB connection failed: {e}")
            return False

    def extract(self):
        conn_str = self.config["connection_string"]
        table = self.config["table_name"]
        limit = self.config.get("limit", 10000)

        conn = psycopg2.connect(conn_str)
        cursor = conn.cursor()

        # Get column names
        cursor.execute(f"SELECT * FROM {table} LIMIT 1")
        self._column_names = [desc[0] for desc in cursor.description]

        # Fetch data
        cursor.execute(f"SELECT * FROM {table} LIMIT {limit}")
        rows = cursor.fetchall()

        # Convert to list of dicts
        self._rows = [
            {col: val for col, val in zip(self._column_names, row)}
            for row in rows
        ]

        conn.close()

    def transform(self) -> IngestibleDataset:
        if self._rows is None:
            raise RuntimeError("transform() called before extract()")

        # Build schema from first row
        schema = {}
        if self._rows:
            for col, val in self._rows[0].items():
                schema[col] = self._infer_postgres_type(val)

        return IngestibleDataset(
            table_name=self.config["table_name"],
            schema=schema,
            rows=self._rows
        )

    @staticmethod
    def _infer_postgres_type(value) -> str:
        if value is None or value == "":
            return "TEXT"
        if isinstance(value, bool):
            return "BOOLEAN"
        if isinstance(value, int):
            return "INTEGER"
        if isinstance(value, float):
            return "DOUBLE PRECISION"
        return "TEXT"
```

### 4. Register Your Extension

Update `__init__.py` to export your new extension:

```python
# backend/Ingestion/__init__.py

from .extension_base import DataSourceExtension
from .csv_extension import CSVExtension
from .database_extension import DatabaseExtension  # Add this
from .dataset_format import IngestibleDataset
from .ingestion_core import create_table_from_dataset

__all__ = [
    "DataSourceExtension",
    "CSVExtension",
    "DatabaseExtension",  # Add this
    "IngestibleDataset",
    "create_table_from_dataset",
]
```

### 5. Wire Into Server (API Endpoint)

In `server.py`, create an endpoint to use your extension:

```python
from Ingestion import DatabaseExtension, create_table_from_dataset

@app.route('/api/ingest/from-database', methods=['POST'])
def ingest_from_database():
    data = request.json

    try:
        # Create extension instance
        ext = DatabaseExtension(
            connection_string=data['connection_string'],
            table_name=data['table_name'],
            limit=data.get('limit', 10000)
        )

        # Validate
        if not ext.validate():
            return {"error": "Invalid configuration"}, 400

        # Extract and transform
        ext.extract()
        dataset = ext.transform()

        # Create table in our database
        table_name = create_table_from_dataset(dataset)

        return {
            "success": True,
            "table_name": table_name,
            "rows_ingested": len(dataset.rows)
        }

    except Exception as e:
        return {"error": str(e)}, 500
```

## Testing Your Extension

Create a test file `test_my_extension.py`:

```python
from Ingestion import YourExtension, IngestibleDataset

def test_your_extension():
    # Create instance with test config
    ext = YourExtension(
        key1="value1",
        key2="value2"
    )

    # Test validate
    assert ext.validate(), "Validation should pass"

    # Test extract
    ext.extract()
    assert ext._data is not None, "Extract should populate data"

    # Test transform
    dataset = ext.transform()
    assert isinstance(dataset, IngestibleDataset)
    assert dataset.table_name
    assert dataset.schema
    assert dataset.rows

    print(f"✓ Test passed: {len(dataset.rows)} rows ingested")

if __name__ == '__main__':
    test_your_extension()
```

## Checklist

- [ ] Created `{name}_extension.py` in `/backend/Ingestion/`
- [ ] Implemented `validate()` method
- [ ] Implemented `extract()` method
- [ ] Implemented `transform()` method returning `IngestibleDataset`
- [ ] Updated `__init__.py` to export the class
- [ ] Created API endpoint in `server.py` (if needed)
- [ ] Added test file and verified it works
- [ ] Documented configuration requirements in docstring

## Best Practices

1. **Error Handling**: Always raise descriptive exceptions in `extract()` and `transform()`
2. **Type Inference**: Use `_infer_postgres_type()` to safely map types
3. **Configuration**: Keep config keys documented in your class docstring
4. **Memory**: For large datasets, consider streaming/pagination in `extract()`
5. **Validation**: Keep `validate()` lightweight - don't fetch all data here
6. **Testing**: Write tests that work without external dependencies if possible

## Common Issues

**Issue**: "IngestibleDataset not serializable"
- **Solution**: Ensure all values in `rows` are JSON-serializable (no custom objects)

**Issue**: "Column names have spaces or special chars"
- **Solution**: Quote column names in SQL: `"{column_name}"`

**Issue**: Memory errors with large datasets
- **Solution**: Implement pagination in `extract()`, yield batches instead of loading all at once

**Issue**: Type inference fails
- **Solution**: Add explicit type mappings in `transform()` instead of relying on inference
