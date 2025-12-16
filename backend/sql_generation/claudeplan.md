# SQL Generation System: Phase 1 Implementation Guide

## Overview

Phase 1 of the SQL Generation System establishes the foundation for metadata-driven SQL query generation. This phase focuses on CSV ingestion, metadata extraction, and database storage architecture - creating a robust backend that will power natural language to SQL conversion in later phases.

## Data Ingestion Flow

The ingestion process converts CSV files into queryable database tables with associated metadata:

1. **Upload Entry Point**: 
   - User uploads CSV file via the `/ingest_and_register` endpoint
   - System reads file content as binary data
   - File metadata stored in the `uploaded_files` table

2. **CSV Analysis**:
   - Content parsed into pandas DataFrame
   - Column types automatically detected (text, numeric, date, boolean)
   - Statistical information extracted (min/max, averages, distributions)
   - Cardinality classification performed (low, medium, high uniqueness)
   - Medium-cardinality columns (≤40% uniqueness) identified

3. **Dynamic Table Creation**:
   - SQL table schema generated from CSV structure
   - Appropriate data types assigned based on column analysis
   - Table name format: `data_{dataset_name}`
   - Metadata columns added: `_row_id`, `_dataset_id`, `_imported_at`
   - Automatic index creation for queryable columns

4. **Data Import**:
   - CSV data loaded into newly created database table
   - Data types converted according to schema
   - Row count and import status tracked

5. **Metadata Document Generation**:
   - Schema documents describing overall dataset structure
   - Column catalog documents with detailed metadata
   - Query pattern documents with example SQL patterns
   - Value chunk documents for medium-cardinality columns
   - All documents stored with vector embeddings in pgvector

## Key Components of Phase 1

### 1. Database Storage Architecture

* **Database-centric approach**: All data stored in PostgreSQL (no filesystem dependencies)
* **Core tables**:
  * `uploaded_files`: Stores raw CSV content and metadata
  * Dynamic `data_{dataset_name}` tables: Created per dataset
  * `document_embeddings`: Vector storage for metadata (using pgvector)

### 2. CSV Analysis & Metadata Extraction

* **Column-level analysis**:
  * Data type detection (text, numeric, date, boolean)
  * Cardinality classification (low, medium, high uniqueness)
  * Statistical information (min/max, averages, distributions)
  * Medium-cardinality detection (≤40% unique values)
* **Value chunking**:
  * Store complete value lists for medium-cardinality columns
  * Chunk large value lists (optimal chunk size ~100 values)

### 3. Document Generation

* **Multiple document types**:
  * Schema documents (overall dataset structure)
  * Column catalog documents (column-specific details)
  * Query pattern documents (SQL examples)
  * Value chunk documents (retrievable value lists)

### 4. Dynamic Table Creation

* **Schema generation**:
  * Convert CSV columns to appropriate SQL data types
  * Add metadata columns (_row_id, _dataset_id, _imported_at)
  * Sanitize column names for SQL compatibility
* **Index creation**:
  * Automatic indexes for frequently queried columns
  * Specialized indexes for date ranges and categorical fields

### 5. Data Refresh Strategy

* **Replace approach**:
  * Drop and recreate tables when data is refreshed
  * Delete and regenerate metadata documents
  * Maintain dataset name continuity

## Implementation Status Based on Files

### Completed Components:

* **CSV analysis framework** (`csv_analyzer.py`):
  * Column type detection
  * Basic statistics calculation
  * SQL type mapping

* **Document generation** (`metadata_docs.py`):
  * Schema document creation
  * Column-level document generation
  * Table summary document creation

* **Table generation** (`table_generator.py`):
  * SQL schema generation
  * Data type mapping
  * Column name sanitization

* **Ingestion pipeline** (`sql_ingest.py`):
  * CSV processing workflow
  * Data import functionality
  * Error handling

* **Database models** (referenced in various files):
  * `UploadedFile` model for CSV storage
  * Vector document storage integration

### Remaining Tasks:

1. **Medium-cardinality detection**:
   * Implement detection of columns with ≤40% uniqueness
   * Add classification logic to `csv_analyzer.py`

2. **Value chunking system**:
   * Create value chunk document generator
   * Implement optimal chunk size determination
   * Add chunk linking to main catalog metadata

3. **API endpoint updates**:
   * Update `/ingest_and_register` to use the new metadata extraction pipeline
   * Add status tracking for processing stages

4. **Testing infrastructure**:
   * Unit tests for metadata extraction accuracy
   * Validation of medium-cardinality detection
   * Performance testing for large CSV files

5. **Data refresh implementation**:
   * Complete the dataset replacement workflow
   * Add cache invalidation during refresh

## Success Criteria for Phase 1

* Upload and process 1000-row CSV in under 30 seconds
* Correctly identify column types with 95% accuracy
* Properly detect and chunk medium-cardinality columns
* Generate comprehensive metadata documents
* Successfully create dynamic tables with appropriate types
* Enable clean data refresh without corruption
* Store and organize value chunks for later retrieval

By the end of Phase 1, the system will have a complete metadata extraction and storage infrastructure, ready for SQL generation capabilities to be added in Phase 2.