"""
pgvector Store Module - PostgreSQL-based Vector Storage

This module provides vector storage and retrieval using pgvector extension in PostgreSQL.
Replaces filesystem-based vector stores (stores/*.json) with database-backed storage.

Features:
- Generate embeddings using OpenAI API
- Store documents with vector embeddings in PostgreSQL
- Fast similarity search using pgvector indexes
- Metadata filtering before vector search
- Collection-based organization
"""

import os
import psycopg2
from psycopg2.extras import Json, RealDictCursor
import json
import uuid
from openai import OpenAI
from typing import List, Dict, Optional, Any
from dotenv import load_dotenv
from pathlib import Path

# Load environment variables
project_root = Path(__file__).parent.parent
load_dotenv(dotenv_path=project_root / '.env')

# Database configuration
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '5432')
DB_NAME = os.getenv('DB_NAME', 'agentnomics')
DB_USER = os.getenv('DB_USER', 'postgres')
DB_PASSWORD = os.getenv('DB_PASSWORD', 'agentnomics_password')

# OpenAI client
client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))


def get_db_connection():
    """
    Get PostgreSQL database connection

    Returns:
        psycopg2.connection: Database connection
    """
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD
    )


def get_embedding(text: str, model: str = "text-embedding-ada-002") -> List[float]:
    """
    Generate embedding using OpenAI Embeddings API

    Args:
        text: Text to embed
        model: OpenAI embedding model (default: text-embedding-ada-002 = 1536 dimensions)

    Returns:
        List of floats representing the embedding vector
    """
    try:
        response = client.embeddings.create(
            input=text,
            model=model
        )
        return response.data[0].embedding
    except Exception as e:
        print(f"Error generating embedding: {e}")
        raise


def store_documents(
    conn,
    documents: List[Dict[str, Any]],
    collection_name: str,
    doc_type: str = 'chunk',
    metadata: Optional[Dict] = None
) -> int:
    """
    Store documents with embeddings in pgvector

    Args:
        conn: psycopg2 connection
        documents: List of documents, each with 'text' and optional 'metadata'
                  Example: [{"text": "...", "metadata": {...}}, ...]
        collection_name: Collection identifier (e.g., "agent_5_metadata")
        doc_type: Type of document - 'chunk', 'schema', 'value_catalog'
        metadata: Additional metadata to add to all documents

    Returns:
        Number of documents inserted

    Example:
        docs = [
            {"text": "Product ABC has rebate 5%", "metadata": {"row": 1}},
            {"text": "Product XYZ has rebate 3%", "metadata": {"row": 2}}
        ]
        store_documents(conn, docs, "rebate_agreement", doc_type="chunk")
    """
    cursor = conn.cursor()
    inserted = 0

    for doc in documents:
        text = doc.get('text', '')
        if not text or not text.strip():
            continue

        doc_metadata = doc.get('metadata', {})

        # Merge additional metadata
        if metadata:
            doc_metadata = {**doc_metadata, **metadata}

        # Generate embedding
        try:
            embedding = get_embedding(text)
        except Exception as e:
            print(f"Skipping document due to embedding error: {e}")
            continue

        # Insert into vector_documents table
        document_id = doc_metadata.get("id") or doc.get("id")
        if not document_id:
            document_id = str(uuid.uuid4())
        else:
            document_id = str(document_id)
        doc_metadata = dict(doc_metadata)  # ensure copy before mutation
        doc_metadata.setdefault("vector_document_id", document_id)

        cursor.execute("""
            INSERT INTO vector_documents (
                id, content, embedding, collection_name, doc_type, metadata
            ) VALUES (%s, %s, %s, %s, %s, %s)
        """, (
            document_id,
            text,
            embedding,
            collection_name,
            doc_type,
            Json(doc_metadata)
        ))
        inserted += 1

    conn.commit()
    return inserted


def search_documents(
    conn,
    query: str,
    collection_name: Optional[str] = None,
    doc_type: Optional[str] = None,
    metadata_filters: Optional[Dict] = None,
    limit: int = 5,
    similarity_threshold: float = 0.0
) -> List[Dict[str, Any]]:
    """
    Search documents using vector similarity

    Args:
        conn: psycopg2 connection
        query: Search query text
        collection_name: Filter by collection (optional)
        doc_type: Filter by document type (optional)
        metadata_filters: Filter by metadata fields (optional)
                         Example: {"agent_id": 5, "report_id": 12}
        limit: Maximum number of results to return
        similarity_threshold: Minimum similarity score (0-1)

    Returns:
        List of documents with similarity scores
        Example: [
            {
                "content": "...",
                "similarity": 0.89,
                "metadata": {...},
                "collection_name": "...",
                "doc_type": "..."
            },
            ...
        ]

    Example:
        results = search_documents(
            conn,
            query="What are the top rebates[OK]",
            collection_name="rebate_agreement",
            limit=5
        )
    """
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    # Generate query embedding
    query_embedding = get_embedding(query)

    # Build SQL query with filters
    sql = """
        SELECT
            content,
            1 - (embedding <=> %s::vector) as similarity,
            metadata,
            collection_name,
            doc_type,
            created_at
        FROM vector_documents
        WHERE 1=1
    """
    params = [query_embedding]

    if collection_name:
        sql += " AND collection_name = %s"
        params.append(collection_name)

    if doc_type:
        sql += " AND doc_type = %s"
        params.append(doc_type)

    # Metadata filters using JSONB operators
    if metadata_filters:
        for key, value in metadata_filters.items():
            sql += f" AND metadata->>%s = %s"
            params.extend([key, str(value)])

    # Similarity threshold
    if similarity_threshold > 0:
        sql += " AND (1 - (embedding <=> %s::vector)) >= %s"
        params.extend([query_embedding, similarity_threshold])

    # Order by similarity and limit
    sql += " ORDER BY embedding <=> %s::vector LIMIT %s"
    params.extend([query_embedding, limit])

    cursor.execute(sql, params)

    results = []
    for row in cursor.fetchall():
        results.append({
            'content': row['content'],
            'similarity': float(row['similarity']),
            'metadata': row['metadata'],
            'collection_name': row['collection_name'],
            'doc_type': row['doc_type'],
            'created_at': row['created_at'].isoformat() if row['created_at'] else None
        })

    return results


def delete_collection(conn, collection_name: str) -> int:
    """
    Delete all documents in a collection

    Args:
        conn: psycopg2 connection
        collection_name: Collection to delete

    Returns:
        Number of documents deleted
    """
    cursor = conn.cursor()
    cursor.execute("""
        DELETE FROM vector_documents WHERE collection_name = %s
    """, (collection_name,))
    deleted = cursor.rowcount
    conn.commit()
    return deleted


def get_collection_stats(conn, collection_name: str) -> Dict[str, Any]:
    """
    Get statistics about a collection

    Args:
        conn: psycopg2 connection
        collection_name: Collection name

    Returns:
        Dictionary with collection statistics
        Example: {
            "collection_name": "rebate_agreement",
            "total_documents": 1247,
            "doc_types": {"chunk": 1200, "schema": 47},
            "created_at": "2025-01-07T10:00:00"
        }
    """
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    # Get total count and earliest created_at
    cursor.execute("""
        SELECT
            COUNT(*) as total_documents,
            MIN(created_at) as created_at
        FROM vector_documents
        WHERE collection_name = %s
    """, (collection_name,))

    result = cursor.fetchone()

    # Get doc_type breakdown
    cursor.execute("""
        SELECT
            doc_type,
            COUNT(*) as count
        FROM vector_documents
        WHERE collection_name = %s
        GROUP BY doc_type
    """, (collection_name,))

    doc_types = {row['doc_type']: row['count'] for row in cursor.fetchall()}

    return {
        'collection_name': collection_name,
        'total_documents': result['total_documents'],
        'doc_types': doc_types,
        'created_at': result['created_at'].isoformat() if result['created_at'] else None
    }


def list_collections(conn) -> List[Dict[str, Any]]:
    """
    List all collections with statistics

    Args:
        conn: psycopg2 connection

    Returns:
        List of collections with statistics
    """
    cursor = conn.cursor(cursor_factory=RealDictCursor)

    cursor.execute("""
        SELECT
            collection_name,
            COUNT(*) as total_documents,
            MIN(created_at) as created_at
        FROM vector_documents
        GROUP BY collection_name
        ORDER BY collection_name
    """)

    return [dict(row) for row in cursor.fetchall()]


# ---------------------------------------------------------------------------
# Lightweight PgVectorStore wrapper for LangGraph SQL agent compatibility
# ---------------------------------------------------------------------------


class PgVectorStore:
    """
    Minimal wrapper exposing the methods expected by sql_agent.*
    Delegates to the module-level helpers above for storage and search.
    """

    def __init__(self):
        pass

    # ---------- DDL operations ----------
    def add_ddl(self, table_name: str, ddl: str) -> str:
        collection = f"ddl_{table_name}"
        conn = get_db_connection()
        try:
            doc_id = str(uuid.uuid4())
            embedding = get_embedding(ddl)
            metadata = Json({"table": table_name, "doc_type": "ddl", "vector_document_id": doc_id})
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO vector_documents (id, content, embedding, collection_name, doc_type, metadata)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (doc_id, ddl, embedding, collection, "ddl", metadata),
                )
            conn.commit()
            return doc_id
        finally:
            conn.close()

    def search_ddl(self, table_name: str, query: str, limit: int = 3) -> List[Dict[str, Any]]:
        collection = f"ddl_{table_name}"
        conn = get_db_connection()
        try:
            results = search_documents(
                conn,
                query=query,
                collection_name=collection,
                doc_type="ddl",
                limit=limit,
                similarity_threshold=0.0,
            )
            return results
        finally:
            conn.close()

    def get_all_ddl_for_table(self, table_name: str) -> List[str]:
        collection = f"ddl_{table_name}"
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT content
                    FROM vector_documents
                    WHERE collection_name = %s AND doc_type = 'ddl'
                    ORDER BY created_at ASC
                    """,
                    (collection,),
                )
                return [row[0] for row in cur.fetchall()]
        finally:
            conn.close()

    def delete_ddl(self, table_name: str) -> int:
        collection = f"ddl_{table_name}"
        conn = get_db_connection()
        try:
            deleted = delete_collection(conn, collection)
            return deleted
        finally:
            conn.close()

    # ---------- Document operations ----------
    def store_documents(self, collection_name: str, documents: List[Dict[str, Any]], doc_type: str = "chunk") -> int:
        conn = get_db_connection()
        try:
            return store_documents(conn, documents, collection_name, doc_type=doc_type)
        finally:
            conn.close()

    def search_documents(
        self,
        query: str,
        collection_name: str = None,
        doc_type: str = None,
        metadata_filters: Optional[Dict] = None,
        limit: int = 5,
        similarity_threshold: float = 0.0,
    ) -> List[Dict[str, Any]]:
        conn = get_db_connection()
        try:
            return search_documents(
                conn,
                query=query,
                collection_name=collection_name,
                doc_type=doc_type,
                metadata_filters=metadata_filters,
                limit=limit,
                similarity_threshold=similarity_threshold,
            )
        finally:
            conn.close()

    def get_collection_stats(self, collection_name: str) -> Dict[str, Any]:
        conn = get_db_connection()
        try:
            return get_collection_stats(conn, collection_name)
        finally:
            conn.close()

    def list_collections(self) -> List[Dict[str, Any]]:
        conn = get_db_connection()
        try:
            return list_collections(conn)
        finally:
            conn.close()

    def delete_collection(self, collection_name: str) -> int:
        conn = get_db_connection()
        try:
            return delete_collection(conn, collection_name)
        finally:
            conn.close()

    # ---------- Health check ----------
    def health_check(self) -> Dict[str, Any]:
        try:
            conn = get_db_connection()
            with conn.cursor() as cur:
                cur.execute("SELECT version();")
                version = cur.fetchone()[0]
            conn.close()
            return {"status": "healthy", "database": version}
        except Exception as e:
            return {"status": "error", "error": str(e)}


_vector_store_instance: Optional[PgVectorStore] = None


def get_vector_store() -> PgVectorStore:
    """
    Return a singleton PgVectorStore instance.
    """
    global _vector_store_instance
    if _vector_store_instance is None:
        _vector_store_instance = PgVectorStore()
    return _vector_store_instance


# Helper function for batch processing
def store_documents_batch(
    conn,
    documents: List[Dict[str, Any]],
    collection_name: str,
    doc_type: str = 'chunk',
    batch_size: int = 100
) -> int:
    """
    Store large number of documents in batches

    Args:
        conn: psycopg2 connection
        documents: List of documents
        collection_name: Collection identifier
        doc_type: Document type
        batch_size: Number of documents to process at once

    Returns:
        Total number of documents inserted
    """
    total_inserted = 0

    for i in range(0, len(documents), batch_size):
        batch = documents[i:i + batch_size]
        inserted = store_documents(conn, batch, collection_name, doc_type)
        total_inserted += inserted
        print(f"Processed batch {i//batch_size + 1}: {inserted} documents inserted")

    return total_inserted


if __name__ == "__main__":
    """
    Test the pgvector store module
    """
    print("Testing pgvector_store module...")

    # Test connection
    try:
        conn = get_db_connection()
        print("✅ Database connection successful")

        # Test embedding generation
        test_embedding = get_embedding("This is a test document")
        print(f"✅ Embedding generated: {len(test_embedding)} dimensions")

        conn.close()
        print("✅ All tests passed!")

    except Exception as e:
        print(f"❌ Error: {e}")
