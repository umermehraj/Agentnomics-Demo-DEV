"""
SQL Generation API Routes

Flask Blueprint with API endpoints for the SQL Generation System:
- File upload and ingestion
- Dataset listing and details
- Table schema information
"""

from flask import Blueprint, request, jsonify, current_app
from werkzeug.utils import secure_filename
from werkzeug.routing import BaseConverter
from sqlalchemy import desc
from datetime import datetime
import json
import uuid as uuid_module

# Import database models
from models import db
from models_sql import UploadedFile

# Import SQL Generation modules
from .sql_ingest import ingest_csv_for_sql, process_uploaded_file


class UUIDConverter(BaseConverter):
    """Custom UUID converter for Flask routes"""
    def to_python(self, value):
        try:
            return uuid_module.UUID(value)
        except ValueError:
            raise ValueError('Invalid UUID format')

    def to_url(self, value):
        return str(value)


# Create Blueprint
sql_gen_bp = Blueprint('sql_generation', __name__, url_prefix='/api/sql_generation')


@sql_gen_bp.record_once
def register_converters(state):
    """Register custom converters when blueprint is registered"""
    state.app.url_map.converters['uuid'] = UUIDConverter


@sql_gen_bp.route('/ingest', methods=['POST'])
def ingest_file():
    """
    Ingest a CSV file for SQL generation

    Request:
        - file: CSV file upload
        - dataset_name: Unique name for the dataset

    Returns:
        JSON response with ingestion status
    """
    # Check if file is provided
    if 'file' not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files['file']
    if not file or file.filename == '':
        return jsonify({"error": "Empty file provided"}), 400

    # Get dataset name from request
    dataset_name = request.form.get('dataset_name')
    if not dataset_name:
        return jsonify({"error": "Dataset name is required"}), 400

    # Check if dataset name already exists
    existing = UploadedFile.query.filter_by(dataset_name=dataset_name).first()
    if existing:
        return jsonify({
            "error": "Dataset name already exists",
            "file_id": existing.id
        }), 400

    # Read file content
    file_content = file.read()
    if not file_content:
        return jsonify({"error": "File content is empty"}), 400

    # Get user ID from request or authentication
    user_id = request.form.get('user_id')

    # Process the file
    result = ingest_csv_for_sql(
        file_content=file_content,
        original_filename=file.filename,
        dataset_name=dataset_name,
        uploaded_by=user_id
    )

    # Debug: Log the result before returning
    current_app.logger.info(f"Ingest result: {result}")
    print(f"[DEBUG] Ingest result: {result}")
    print(f"[DEBUG] Result keys: {list(result.keys()) if isinstance(result, dict) else 'Not a dict'}")

    if isinstance(result, dict) and 'file_id' in result:
        print(f"[DEBUG] file_id found: {result['file_id']}")
    else:
        print(f"[DEBUG] file_id NOT found in result")

    return jsonify(result)


@sql_gen_bp.route('/datasets', methods=['GET'])
def list_datasets():
    """
    List all available datasets

    Returns:
        List of datasets with basic information
    """
    datasets = UploadedFile.query.order_by(desc(UploadedFile.uploaded_at)).all()
    return jsonify([{
        'id': d.id,
        'uuid': str(d.uuid),
        'dataset_name': d.dataset_name,
        'filename': d.original_filename,
        'status': d.status,
        'row_count': d.row_count,
        'column_count': d.column_count,
        'uploaded_at': d.uploaded_at.isoformat() if d.uploaded_at else None,
        'db_table_name': d.db_table_name
    } for d in datasets])


@sql_gen_bp.route('/datasets/<int:dataset_id>', methods=['GET'])
def get_dataset(dataset_id):
    """
    Get detailed information about a dataset

    Returns:
        Dataset details including column analysis
    """
    dataset = UploadedFile.query.get(dataset_id)
    if not dataset:
        return jsonify({"error": "Dataset not found"}), 404

    return jsonify(dataset.to_dict())


@sql_gen_bp.route('/datasets/<int:dataset_id>/columns', methods=['GET'])
def get_dataset_columns(dataset_id):
    """
    Get column information for a dataset

    Returns:
        Column analysis information
    """
    dataset = UploadedFile.query.get(dataset_id)
    if not dataset:
        return jsonify({"error": "Dataset not found"}), 404

    if not dataset.column_analysis:
        return jsonify({"error": "Column analysis not available"}), 404

    return jsonify(dataset.column_analysis.get('columns', {}))


@sql_gen_bp.route('/datasets/<int:dataset_id>/reprocess', methods=['POST'])
def reprocess_dataset(dataset_id):
    """
    Reprocess an existing dataset

    Returns:
        Processing results
    """
    dataset = UploadedFile.query.get(dataset_id)
    if not dataset:
        return jsonify({"error": "Dataset not found"}), 404

    # Process the file
    result = process_uploaded_file(dataset.id)

    return jsonify(result)


@sql_gen_bp.route('/datasets/<int:dataset_id>/schema', methods=['GET'])
def get_dataset_schema(dataset_id):
    """
    Get complete schema information for a dataset including DDL, sample queries, and table info

    This endpoint provides all the information needed for users to understand
    and query the created SQL table.

    Returns:
        Complete schema information ready for display or programmatic use
    """
    from .schema_utils import get_query_ready_info

    dataset = UploadedFile.query.get(dataset_id)
    if not dataset:
        return jsonify({"error": "Dataset not found"}), 404

    # Get complete query-ready information
    schema_info = get_query_ready_info(dataset.to_dict())

    return jsonify(schema_info)


@sql_gen_bp.route('/datasets/<int:dataset_id>/ddl', methods=['GET'])
def get_dataset_ddl(dataset_id):
    """
    Get just the DDL statement for a dataset's table

    Returns:
        DDL statement as plain text or JSON
    """
    from .schema_utils import generate_ddl_for_display

    dataset = UploadedFile.query.get(dataset_id)
    if not dataset:
        return jsonify({"error": "Dataset not found"}), 404

    ddl = generate_ddl_for_display(dataset.to_dict())

    # Return as plain text if requested
    if request.args.get('format') == 'text':
        from flask import Response
        return Response(ddl, mimetype='text/plain')

    return jsonify({"ddl": ddl, "table_name": dataset.db_table_name})


@sql_gen_bp.route('/datasets/<int:dataset_id>/queries', methods=['GET'])
def get_sample_queries(dataset_id):
    """
    Get sample SQL queries for a dataset

    Returns:
        Sample queries as text or JSON
    """
    from .schema_utils import generate_sample_queries

    dataset = UploadedFile.query.get(dataset_id)
    if not dataset:
        return jsonify({"error": "Dataset not found"}), 404

    queries = generate_sample_queries(dataset.to_dict())

    # Return as plain text if requested
    if request.args.get('format') == 'text':
        from flask import Response
        return Response(queries, mimetype='text/plain')

    return jsonify({"queries": queries, "table_name": dataset.db_table_name})


@sql_gen_bp.route('/datasets/<int:dataset_id>/table-info', methods=['GET'])
def get_table_info(dataset_id):
    """
    Get summary information about the dataset's table

    Returns:
        Table summary information
    """
    from .schema_utils import get_table_info_summary

    dataset = UploadedFile.query.get(dataset_id)
    if not dataset:
        return jsonify({"error": "Dataset not found"}), 404

    table_info = get_table_info_summary(dataset.to_dict())

    return jsonify(table_info)


@sql_gen_bp.route('/debug/routes', methods=['GET'])
def debug_routes():
    """Debug endpoint to list all routes"""
    routes = []
    for rule in current_app.url_map.iter_rules():
        if rule.endpoint.startswith('sql_generation'):
            routes.append({
                'endpoint': rule.endpoint,
                'methods': list(rule.methods),
                'rule': str(rule)
            })
    return jsonify(routes)


@sql_gen_bp.route('/debug/test', methods=['DELETE'])
def debug_test():
    """Debug endpoint to test DELETE method"""
    return jsonify({"message": "DELETE method working", "endpoint": "debug_test"})


@sql_gen_bp.route('/datasets/<int:dataset_id>', methods=['DELETE'])
def delete_dataset(dataset_id):
    """
    Delete a dataset and all associated data (by integer ID)
    
    This will:
    1. Delete the dataset record from uploaded_files table
    2. Drop the associated SQL table if it exists
    3. Clean up vector collection
    
    Returns:
        JSON response with deletion status
    """
    try:
        current_app.logger.info(f"Attempting to delete dataset with ID: {dataset_id}")
        return _delete_dataset_by_id(dataset_id)
    except Exception as e:
        current_app.logger.error(f"Error in delete_dataset: {str(e)}")
        return jsonify({
            "success": False,
            "error": f"Failed to delete dataset: {str(e)}"
        }), 500


@sql_gen_bp.route('/datasets/uuid/<uuid:dataset_uuid>', methods=['DELETE'])
def delete_dataset_by_uuid(dataset_uuid):
    """
    Delete a dataset and all associated data (by UUID)
    
    This will:
    1. Delete the dataset record from uploaded_files table
    2. Drop the associated SQL table if it exists
    3. Clean up vector collection
    
    Returns:
        JSON response with deletion status
    """
    try:
        current_app.logger.info(f"Attempting to delete dataset with UUID: {dataset_uuid}")
        # Find dataset by UUID
        dataset = UploadedFile.query.filter_by(uuid=dataset_uuid).first()
        if not dataset:
            return jsonify({"error": "Dataset not found"}), 404
        
        return _delete_dataset_by_id(dataset.id)
    except Exception as e:
        current_app.logger.error(f"Error in delete_dataset_by_uuid: {str(e)}")
        return jsonify({
            "success": False,
            "error": f"Failed to delete dataset: {str(e)}"
        }), 500


@sql_gen_bp.route('/datasets/uuid/<string:dataset_uuid>', methods=['DELETE'])
def delete_dataset_by_uuid_string(dataset_uuid):
    """
    Delete a dataset and all associated data (by UUID string - fallback route)
    
    This will:
    1. Delete the dataset record from uploaded_files table
    2. Drop the associated SQL table if it exists
    3. Clean up vector collection
    
    Returns:
        JSON response with deletion status
    """
    try:
        current_app.logger.info(f"Attempting to delete dataset with UUID string: {dataset_uuid}")
        
        # Validate UUID format
        try:
            uuid_obj = uuid_module.UUID(dataset_uuid)
        except ValueError:
            return jsonify({"error": "Invalid UUID format"}), 400
        
        # Find dataset by UUID
        dataset = UploadedFile.query.filter_by(uuid=uuid_obj).first()
        if not dataset:
            return jsonify({"error": "Dataset not found"}), 404
        
        return _delete_dataset_by_id(dataset.id)
    except Exception as e:
        current_app.logger.error(f"Error in delete_dataset_by_uuid_string: {str(e)}")
        return jsonify({
            "success": False,
            "error": f"Failed to delete dataset: {str(e)}"
        }), 500


def _delete_dataset_by_id(dataset_id):
    """
    Internal function to handle dataset deletion logic
    
    Args:
        dataset_id: Integer ID of the dataset to delete
    
    Returns:
        JSON response with deletion status
    """
    from sqlalchemy import text
    from pgvector_store import get_db_connection
    
    dataset = UploadedFile.query.get(dataset_id)
    if not dataset:
        return jsonify({"error": "Dataset not found"}), 404
    
    try:
        # Store information before deletion
        table_name = dataset.db_table_name
        vector_collection = dataset.vector_collection_name
        dataset_name = dataset.dataset_name
        
        # Step 1: Drop the SQL table if it exists
        if table_name:
            try:
                engine = db.get_engine()
                with engine.connect() as connection:
                    # Check if table exists first
                    check_query = text("""
                        SELECT EXISTS (
                            SELECT FROM information_schema.tables 
                            WHERE table_schema = 'public' 
                            AND table_name = :table_name
                        )
                    """)
                    table_exists = connection.execute(check_query, {"table_name": table_name}).scalar()
                    
                    if table_exists:
                        # Drop the table
                        drop_query = text(f"DROP TABLE IF EXISTS {table_name} CASCADE")
                        connection.execute(drop_query)
                        connection.commit()
                        print(f"Dropped SQL table: {table_name}")
                    
            except Exception as e:
                print(f"Warning: Could not drop table {table_name}: {str(e)}")
        
        # Step 2: Clean up vector collection
        if vector_collection:
            try:
                conn = get_db_connection()
                with conn.cursor() as cur:
                    # Delete all documents from this collection
                    cur.execute(
                        "DELETE FROM documents WHERE collection_name = %s",
                        (vector_collection,)
                    )
                    deleted_docs = cur.rowcount
                    conn.commit()
                    print(f"Deleted {deleted_docs} vector documents from collection: {vector_collection}")
                conn.close()
                
            except Exception as e:
                print(f"Warning: Could not clean up vector collection {vector_collection}: {str(e)}")
        
        # Step 3: Delete the uploaded file record
        db.session.delete(dataset)
        db.session.commit()
        
        return jsonify({
            "success": True,
            "message": f"Dataset '{dataset_name}' deleted successfully",
            "deleted_items": {
                "dataset_record": True,
                "sql_table": table_name if table_name else None,
                "vector_collection": vector_collection if vector_collection else None
            }
        })
        
    except Exception as e:
        db.session.rollback()
        return jsonify({
            "success": False,
            "error": f"Failed to delete dataset: {str(e)}"
        }), 500


@sql_gen_bp.route('/datasets/<int:dataset_id>/vectorized-columns', methods=['GET'])
def get_vectorized_columns(dataset_id):
    """
    Get information about vectorized columns for a dataset

    Returns:
        Information about which columns were selected for vectorization and their stats
    """
    from .value_vectorizer import detect_medium_cardinality_columns, get_vectorized_columns_info
    from pgvector_store import get_db_connection

    dataset = UploadedFile.query.get(dataset_id)
    if not dataset:
        return jsonify({"error": "Dataset not found"}), 404

    if not dataset.column_analysis:
        return jsonify({"error": "Column analysis not available"}), 404

    try:
        # Get cardinality analysis
        cardinality_analysis = detect_medium_cardinality_columns(dataset.column_analysis)

        # Get stored vector info from database
        conn = get_db_connection()
        vectorized_info = get_vectorized_columns_info(dataset.id, conn)
        conn.close()

        return jsonify({
            'dataset_id': dataset_id,
            'dataset_name': dataset.dataset_name,
            'cardinality_analysis': cardinality_analysis,
            'vectorized_columns': vectorized_info
        })

    except Exception as e:
        current_app.logger.error(f"Error getting vectorized columns: {str(e)}")
        return jsonify({"error": str(e)}), 500


@sql_gen_bp.route('/datasets/<int:dataset_id>/columns/<col_name>/values', methods=['GET'])
def get_column_values(dataset_id, col_name):
    """
    Get vectorized values for a specific column

    Query parameters:
        - limit: Maximum number of values to return (default 50)
        - order_by: 'frequency' (default) or 'value'

    Returns:
        List of values with their frequencies
    """
    from .value_vectorizer import get_column_value_samples
    from pgvector_store import get_db_connection

    dataset = UploadedFile.query.get(dataset_id)
    if not dataset:
        return jsonify({"error": "Dataset not found"}), 404

    try:
        limit = request.args.get('limit', 50, type=int)
        order_by = request.args.get('order_by', 'frequency')

        conn = get_db_connection()
        values = get_column_value_samples(dataset.id, col_name, conn, limit, order_by)
        conn.close()

        return jsonify({
            'column_name': col_name,
            'dataset_id': dataset_id,
            'values': values,
            'total_returned': len(values)
        })

    except Exception as e:
        current_app.logger.error(f"Error getting column values: {str(e)}")
        return jsonify({"error": str(e)}), 500


@sql_gen_bp.route('/datasets/<int:dataset_id>/columns/<col_name>/search', methods=['POST'])
def search_column_values(dataset_id, col_name):
    """
    Search for similar values in a column using vector similarity

    Request JSON:
        - search_value: Value to search for (required)
        - top_k: Number of results to return (default 5)
        - similarity_threshold: Minimum similarity score 0-1 (default 0.5)

    Returns:
        List of similar values with similarity scores
    """
    from .value_vectorizer import search_similar_values
    from pgvector_store import get_db_connection

    dataset = UploadedFile.query.get(dataset_id)
    if not dataset:
        return jsonify({"error": "Dataset not found"}), 404

    try:
        data = request.get_json()
        search_value = data.get('search_value')

        if not search_value:
            return jsonify({"error": "search_value is required"}), 400

        top_k = data.get('top_k', 5)
        similarity_threshold = data.get('similarity_threshold', 0.5)

        conn = get_db_connection()
        results = search_similar_values(
            dataset.id,
            col_name,
            search_value,
            conn,
            top_k,
            similarity_threshold
        )
        conn.close()

        return jsonify({
            'column_name': col_name,
            'search_value': search_value,
            'dataset_id': dataset_id,
            'results': results,
            'results_count': len(results)
        })

    except Exception as e:
        current_app.logger.error(f"Error searching column values: {str(e)}")
        return jsonify({"error": str(e)}), 500


def register_blueprint(app):
    """
    Register the blueprint with the Flask application

    Args:
        app: Flask application
    """
    app.register_blueprint(sql_gen_bp)

    # Create database tables
    with app.app_context():
        db.create_all()

    print("SQL Generation routes registered")