"""
SQL Ingestion System

Main module for SQL Generation System's ingestion process.
Handles the complete ingestion flow:
1. CSV parsing and metadata extraction
2. Dynamic SQL table creation
3. Data import into SQL tables
4. Metadata document generation
5. Vector embedding creation

This module is used by the API endpoint for ingesting new data.
"""

import io
import pandas as pd
from datetime import datetime
from typing import Dict, Any, List, Tuple, Optional

# Import database models
from models import db
from models_sql import UploadedFile

# Import SQL Generation modules
from .csv_analyzer import analyze_csv, load_csv_to_dataframe
from .table_generator import generate_table_schema, create_table_and_import_data
from .metadata_docs import create_all_documents
from .value_vectorizer import (
    detect_medium_cardinality_columns,
    extract_column_values,
    vectorize_values,
    store_value_vectors
)

# Import vector store functions
from pgvector_store import get_db_connection, store_documents


def process_uploaded_file(file_id: int) -> Dict[str, Any]:
    """
    Process an uploaded file to:
    1. Analyze CSV content
    2. Create SQL table
    3. Import data
    4. Generate vector documents

    Args:
        file_id: ID of the UploadedFile record

    Returns:
        Dictionary with processing results
    """
    # Retrieve the uploaded file record
    uploaded_file = UploadedFile.query.get(file_id)
    if not uploaded_file or not uploaded_file.file_content:
        return {"error": "File not found or empty"}

    try:
        # Update status to processing
        uploaded_file.status = "processing"
        db.session.commit()

        # Step 1: Analyze CSV content
        analysis = analyze_csv(
            uploaded_file.file_content,
            uploaded_file.original_filename,
            uploaded_file.dataset_name
        )

        # Store analysis in the database
        uploaded_file.column_analysis = analysis
        uploaded_file.row_count = analysis['row_count']
        uploaded_file.column_count = analysis['column_count']
        db.session.commit()

        # Step 2: Generate table schema
        sql_schema, table_name = generate_table_schema(analysis)
        uploaded_file.db_table_name = table_name

        # Step 3: Create DataFrame and import data
        df = load_csv_to_dataframe(
            uploaded_file.file_content,
            uploaded_file.original_filename
        )

        # Get SQLAlchemy engine
        engine = db.get_engine()

        # Step 4: Create table and import data
        rows_imported = create_table_and_import_data(
            df=df,
            table_name=table_name,
            dataset_id=uploaded_file.id,
            analysis=analysis,
            engine=engine
        )

        # Step 5: Generate metadata documents
        documents = create_all_documents(
            analysis=analysis,
            dataset_name=uploaded_file.dataset_name,
            table_name=table_name
        )

        # Step 6: Store documents in vector database
        vector_collection_name = f"sql_{uploaded_file.id}"
        uploaded_file.vector_collection_name = vector_collection_name

        # Connect to pgvector database
        conn = get_db_connection()

        # Store documents with appropriate doc_types
        document_counts = {}
        for doc in documents:
            doc_type = doc['metadata']['doc_type']
            if doc_type not in document_counts:
                document_counts[doc_type] = 0

            # Store single document
            count = store_documents(conn, [doc], vector_collection_name, doc_type=doc_type)
            document_counts[doc_type] += count

        conn.close()

        # Step 7: Vectorize medium-cardinality column values
        vectorization_results = {
            'vectorized_columns': {},
            'total_values_vectorized': 0,
            'error': None
        }

        try:
            # Detect medium-cardinality columns
            medium_cardinality_cols = detect_medium_cardinality_columns(analysis)

            # Get DB connection for value storage
            vec_conn = get_db_connection()

            # Process each selected column
            for col_name, col_info in medium_cardinality_cols.items():
                if col_info['selected']:
                    try:
                        # Extract unique values from the dataframe
                        unique_values = df[col_name].unique().tolist()
                        value_counts = df[col_name].value_counts().to_dict()

                        # Extract values with frequencies
                        values_with_meta = extract_column_values(unique_values, value_counts)

                        # Generate embeddings
                        vectorized, vectorization_plan = vectorize_values(
                            values_with_meta,
                            col_name,
                            uploaded_file.dataset_name,
                            return_plan=True
                        )

                        # Store in database
                        stored_count = store_value_vectors(
                            uploaded_file.id,
                            col_name,
                            vectorized,
                            vec_conn
                        )

                        col_result = {
                            'values_vectorized': stored_count,
                            'unique_count': col_info['unique_count'],
                            'uniqueness_percentage': col_info['uniqueness_percentage'],
                            'values_considered': vectorization_plan.get('values_considered'),
                            'original_unique_values': vectorization_plan.get('original_unique_values'),
                            'embedding_strategy': vectorization_plan.get('embedding_strategy'),
                        }
                        if vectorization_plan.get('truncated_from'):
                            col_result['truncated_from'] = vectorization_plan['truncated_from']
                        if vectorization_plan.get('embedding_strategy_reason'):
                            col_result['strategy_reason'] = vectorization_plan['embedding_strategy_reason']

                        vectorization_results['vectorized_columns'][col_name] = col_result
                        vectorization_results['total_values_vectorized'] += stored_count

                        print(f"Vectorized {stored_count} values from column {col_name} using {col_result.get('embedding_strategy')} embeddings")

                    except Exception as col_error:
                        print(f"Error vectorizing column {col_name}: {str(col_error)}")

            vec_conn.close()

        except Exception as vec_error:
            vectorization_results['error'] = str(vec_error)
            print(f"Error in value vectorization: {str(vec_error)}")

        # Update status and timestamps
        uploaded_file.status = "ready"
        uploaded_file.processed_at = datetime.utcnow()
        db.session.commit()

        # Return results
        result = {
            "success": True,
            "file_id": uploaded_file.id,
            "dataset_name": uploaded_file.dataset_name,
            "table_name": table_name,
            "row_count": analysis['row_count'],
            "column_count": analysis['column_count'],
            "vector_collection": vector_collection_name,
            "document_counts": document_counts,
            "vectorization": vectorization_results
        }

        # Debug logging
        print(f"[SQL_INGEST] Successfully processed dataset '{uploaded_file.dataset_name}' with ID {uploaded_file.id}")
        print(f"[SQL_INGEST] Created table '{table_name}' with {analysis['row_count']} rows, {analysis['column_count']} columns")
        print(f"[SQL_INGEST] Vectorized {vectorization_results['total_values_vectorized']} values from {len(vectorization_results['vectorized_columns'])} columns")
        print(f"[SQL_INGEST] Returning result with file_id: {result.get('file_id')}")

        return result

    except Exception as e:
        # Debug: Print full traceback
        import traceback
        print(f"[SQL_INGEST] Error during processing:")
        print(traceback.format_exc())

        # Update status to error
        uploaded_file.status = "error"
        # Truncate error message if too long (keep first 2000 chars for debugging)
        error_message = str(e)
        if len(error_message) > 2000:
            error_message = error_message[:1900] + "... [error message truncated]"
        uploaded_file.status_message = error_message
        db.session.commit()

        # Return error
        return {
            "success": False,
            "error": error_message,
            "file_id": uploaded_file.id
        }


def ingest_csv_for_sql(file_content: bytes,
                     original_filename: str,
                     dataset_name: str,
                     uploaded_by: Optional[int] = None) -> Dict[str, Any]:
    """
    Main ingestion function for SQL Generation System.
    Creates a new UploadedFile record and processes it.

    Args:
        file_content: Binary file content
        original_filename: Original filename
        dataset_name: Dataset name
        uploaded_by: User ID who uploaded the file (optional)

    Returns:
        Dictionary with processing results
    """
    try:
        # Create UploadedFile record
        uploaded_file = UploadedFile(
            filename=original_filename.replace(' ', '_'),
            original_filename=original_filename,
            dataset_name=dataset_name,
            file_content=file_content,
            file_size=len(file_content),
            mime_type='text/csv',  # Assuming CSV
            status='pending',
            uploaded_by=uploaded_by
        )

        db.session.add(uploaded_file)
        db.session.commit()

        # Process the file
        result = process_uploaded_file(uploaded_file.id)

        # Debug logging
        print(f"[DEBUG] process_uploaded_file returned: {result}")
        print(f"[DEBUG] uploaded_file.id: {uploaded_file.id}")

        return result

    except Exception as e:
        # Debug: Print full traceback
        import traceback
        print(f"[INGEST_CSV_FOR_SQL] Error during ingestion:")
        print(traceback.format_exc())

        return {
            "success": False,
            "error": str(e)
        }
