"""
SQL Generation System Models

This module contains database models specific to the SQL Generation System.
Extends the Phase 1 models with additional tables for raw file storage and SQL data.
"""

from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy import LargeBinary
from datetime import datetime
import uuid

# For pgvector support
try:
    from pgvector.sqlalchemy import Vector
except ImportError:
    Vector = None

# Import db instance from existing models to share the same connection
from models import db


class UploadedFile(db.Model):
    """
    Stores raw uploaded files and processing status
    Files are stored directly in the database for easy access
    """
    __tablename__ = 'uploaded_files'

    # Primary Key
    id = db.Column(db.Integer, primary_key=True)
    uuid = db.Column(UUID(as_uuid=True), default=uuid.uuid4, unique=True, nullable=False)

    # File Information
    filename = db.Column(db.String(255), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    dataset_name = db.Column(db.String(255), nullable=False, unique=True)

    # Raw Content
    file_content = db.Column(LargeBinary, nullable=False)
    file_size = db.Column(db.Integer)
    mime_type = db.Column(db.String(100))

    # S3 Storage (NEW)
    s3_key = db.Column(db.String(500))  # S3 object key (path)
    s3_bucket = db.Column(db.String(255), default='agentnomics-files-20251007-222827')
    s3_url = db.Column(db.String(500))  # Full S3 URL for direct access

    # Processing Status
    status = db.Column(db.String(50), default='processing')  # processing, ready, error
    status_message = db.Column(db.Text)  # Use Text for unlimited length

    # Table Mapping for SQL Queries
    db_table_name = db.Column(db.String(255))
    db_schema = db.Column(db.String(100), default='public')

    # Analysis Results
    column_analysis = db.Column(JSONB)  # Detailed column analysis
    row_count = db.Column(db.Integer)
    column_count = db.Column(db.Integer)

    # Vector Collection (for metadata retrieval)
    vector_collection_name = db.Column(db.String(255))

    # User Info & Timestamps
    uploaded_by = db.Column(db.Integer)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)
    processed_at = db.Column(db.DateTime)

    # Indexes
    __table_args__ = (
        db.Index('idx_uploaded_files_name', 'dataset_name'),
        db.Index('idx_uploaded_files_status', 'status'),
        db.Index('idx_uploaded_files_table', 'db_table_name'),
    )

    def to_dict(self, include_content=False):
        data = {
            'id': self.id,
            'uuid': str(self.uuid),
            'filename': self.filename,
            'original_filename': self.original_filename,
            'dataset_name': self.dataset_name,
            'file_size': self.file_size,
            'mime_type': self.mime_type,
            'status': self.status,
            'status_message': self.status_message,
            'db_table_name': self.db_table_name,
            'db_schema': self.db_schema,
            'column_analysis': self.column_analysis,
            'row_count': self.row_count,
            'column_count': self.column_count,
            'vector_collection_name': self.vector_collection_name,
            'uploaded_by': self.uploaded_by,
            'uploaded_at': self.uploaded_at.isoformat() if self.uploaded_at else None,
            'processed_at': self.processed_at.isoformat() if self.processed_at else None
        }

        # Only include file content when explicitly requested (binary data)
        if include_content and self.file_content:
            data['file_content_size'] = len(self.file_content)

        return data


class ValueEmbedding(db.Model):
    """
    Stores vector embeddings for unique values from medium-cardinality columns.
    Enables semantic matching and validation of categorical values.
    """
    __tablename__ = 'value_embeddings'

    # Primary Key
    id = db.Column(db.Integer, primary_key=True)

    # Foreign Key Reference
    dataset_id = db.Column(db.Integer, nullable=False)

    # Column Information
    column_name = db.Column(db.String(255), nullable=False)
    value = db.Column(db.Text, nullable=False)

    # Frequency Data
    frequency = db.Column(db.Integer, default=1)

    # Vector Embedding (1536 dimensions for OpenAI embeddings)
    if Vector is not None:
        embedding = db.Column(Vector(1536), nullable=False)
    else:
        # Fallback to JSONB if pgvector not available
        embedding = db.Column(JSONB, nullable=False)

    # Timestamps
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Indexes for efficient querying
    __table_args__ = (
        db.Index('idx_value_embeddings_dataset', 'dataset_id'),
        db.Index('idx_value_embeddings_column', 'dataset_id', 'column_name'),
        db.Index('idx_value_embeddings_value', 'dataset_id', 'column_name', 'value', unique=True),
        # pgvector index will be created if available
    )

    def to_dict(self):
        return {
            'id': self.id,
            'dataset_id': self.dataset_id,
            'column_name': self.column_name,
            'value': self.value,
            'frequency': self.frequency,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }
