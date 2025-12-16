# SQL Generation System

The SQL Generation System provides a foundation for converting natural language questions into SQL queries using metadata-driven retrieval. This implementation covers Phase 1A of the system, establishing the core infrastructure for SQL generation.

## System Architecture

The SQL Generation System consists of several key components:

1. **CSV Ingestion**: Parses and analyzes CSV files to extract metadata
2. **Column Type Detection**: Automatically determines data types and statistical information
3. **Dynamic Table Generation**: Creates SQL tables with appropriate column types
4. **Metadata Document Generation**: Creates vector-searchable documents for SQL context
5. **API Layer**: Exposes endpoints for file upload, ingestion, and metadata retrieval

## Database Tables

The system introduces new database tables:

- `uploaded_files`: Stores raw file data and metadata
- `vector_documents`: Uses existing table with specific `doc_type` values for SQL context

## Directory Structure

```
backend/
  ├── sql_generation/
  │   ├── __init__.py      # Package initialization
  │   ├── csv_analyzer.py  # CSV analysis and column type detection
  │   ├── table_generator.py # SQL table creation utilities
  │   ├── metadata_docs.py # Vector document generation
  │   ├── routes.py        # API endpoints
  │   └── sql_ingest.py    # Main ingestion workflow
  └── models_sql.py        # SQL-specific database models
```

## API Endpoints

The SQL Generation API is exposed under the `/api/sql_generation` prefix:

- `POST /api/sql_generation/ingest` - Upload and ingest CSV file
- `GET /api/sql_generation/datasets` - List all available datasets
- `GET /api/sql_generation/datasets/{id}` - Get detailed information about a dataset
- `GET /api/sql_generation/datasets/{id}/columns` - Get column information for a dataset
- `POST /api/sql_generation/datasets/{id}/reprocess` - Reprocess an existing dataset

## Ingestion Flow

1. User uploads CSV file via the API
2. System saves raw binary data to the `uploaded_files` table
3. CSV analyzer extracts metadata, detects column types, and generates statistics
4. System creates a dynamic SQL table with appropriate column types
5. Data is imported from CSV to the SQL table
6. Metadata documents are generated and stored with vector embeddings

## Vector Embedding Documents

Several document types are created:

- `schema`: Overall table schema information
- `column_metadata`: Detailed information about each column
- `sql_summary`: SQL-oriented documentation with example queries
- `value_catalog`: Catalog of categorical values

## Installation

1. Update the server.py file according to the instructions in server_update.py
2. Make sure PostgreSQL with pgvector extension is installed
3. Restart the Flask server

## Usage

1. Use the test page at `/sql_generation_test.html` to explore the API
2. Upload a CSV file via the API
3. Query the metadata and table information

## Next Steps

Future phases will:

1. Implement SQL query generation from natural language
2. Add SQL validation and execution
3. Generate natural language answers from query results

## Requirements

- pandas
- SQLAlchemy
- pgvector
- flask