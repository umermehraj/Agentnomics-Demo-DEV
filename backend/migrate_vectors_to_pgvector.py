"""
Migrate Filesystem Vector Stores to pgvector

This script migrates existing filesystem-based vector stores (stores/*.json)
to PostgreSQL-based pgvector storage.

Process:
1. Scan stores/ directory for all vector store collections
2. Load default__vector_store.json files
3. Extract embeddings and document content
4. Load corresponding docstore.json for full document text
5. Insert into vector_documents table in PostgreSQL
"""

import os
import json
from pathlib import Path
from typing import Dict, List, Any
import psycopg2
from psycopg2.extras import Json
from dotenv import load_dotenv

# Load environment variables
project_root = Path(__file__).parent.parent
load_dotenv(dotenv_path=project_root / '.env')

# Database configuration
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = os.getenv('DB_PORT', '5432')
DB_NAME = os.getenv('DB_NAME', 'agentnomics')
DB_USER = os.getenv('DB_USER', 'postgres')
DB_PASSWORD = os.getenv('DB_PASSWORD', 'agentnomics_password')


def get_db_connection():
    """Get PostgreSQL database connection"""
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD
    )


def find_vector_store_collections():
    """
    Find all vector store collections in stores/ directory

    Returns:
        List of tuples: (collection_name, vector_store_path, docstore_path)
    """
    stores_dir = project_root / 'stores'

    if not stores_dir.exists():
        print(f"⚠️  Stores directory not found: {stores_dir}")
        return []

    collections = []

    # Scan all subdirectories in stores/
    for collection_dir in stores_dir.iterdir():
        if not collection_dir.is_dir():
            continue

        collection_name = collection_dir.name

        # Look for default__vector_store.json
        vector_store_file = collection_dir / 'default__vector_store.json'
        docstore_file = collection_dir / 'docstore.json'

        if vector_store_file.exists() and docstore_file.exists():
            collections.append((
                collection_name,
                vector_store_file,
                docstore_file
            ))

    return collections


def load_vector_store(vector_store_path: Path) -> Dict[str, Any]:
    """
    Load vector store JSON file

    Returns:
        Dictionary with embedding_dict and metadata_dict
    """
    with open(vector_store_path, 'r') as f:
        return json.load(f)


def load_docstore(docstore_path: Path) -> Dict[str, Any]:
    """
    Load document store JSON file

    Returns:
        Dictionary mapping doc IDs to full documents
    """
    with open(docstore_path, 'r') as f:
        data = json.load(f)
        return data.get('docstore/data', {})


def migrate_collection(
    conn,
    collection_name: str,
    vector_store_path: Path,
    docstore_path: Path,
    dry_run: bool = False
) -> int:
    """
    Migrate a single collection from filesystem to pgvector

    Args:
        conn: Database connection
        collection_name: Name of collection
        vector_store_path: Path to default__vector_store.json
        docstore_path: Path to docstore.json
        dry_run: If True, don't actually insert (just count)

    Returns:
        Number of documents migrated
    """
    print(f"\n{'=' * 60}")
    print(f"Migrating Collection: {collection_name}")
    print(f"{'=' * 60}")

    # Load vector store and docstore
    try:
        vector_store = load_vector_store(vector_store_path)
        docstore = load_docstore(docstore_path)
    except Exception as e:
        print(f"❌ Error loading files: {e}")
        return 0

    embedding_dict = vector_store.get('embedding_dict', {})
    print(f"Found {len(embedding_dict)} embeddings")
    print(f"Found {len(docstore)} documents")

    if not embedding_dict:
        print("⚠️  No embeddings found in vector store")
        return 0

    # Migrate each document
    cursor = conn.cursor()
    migrated = 0

    for doc_id, embedding in embedding_dict.items():
        # Get document content from docstore
        doc_data = docstore.get(doc_id)

        if not doc_data:
            print(f"⚠️  Document {doc_id} not found in docstore, skipping")
            continue

        # Extract text content
        # LlamaIndex stores documents with __data__ wrapper
        if isinstance(doc_data, dict):
            doc_obj = doc_data.get('__data__', doc_data)
            content = doc_obj.get('text', '') or doc_obj.get('content', '')
            metadata = doc_obj.get('metadata', {})
        else:
            content = str(doc_data)
            metadata = {}

        if not content or not content.strip():
            print(f"⚠️  Empty content for {doc_id}, skipping")
            continue

        # Validate embedding
        if not isinstance(embedding, list) or len(embedding) != 1536:
            print(f"⚠️  Invalid embedding for {doc_id}, skipping")
            continue

        # Insert into PostgreSQL
        if not dry_run:
            try:
                cursor.execute("""
                    INSERT INTO vector_documents (
                        content, embedding, collection_name, doc_type, metadata
                    ) VALUES (%s, %s, %s, %s, %s)
                """, (
                    content,
                    embedding,
                    collection_name,
                    'chunk',  # Default to 'chunk' type
                    Json(metadata)
                ))
                migrated += 1

                if migrated % 100 == 0:
                    print(f"  Migrated {migrated} documents...")

            except Exception as e:
                print(f"❌ Error inserting {doc_id}: {e}")
                continue
        else:
            migrated += 1

    if not dry_run:
        conn.commit()

    print(f"✅ Migrated {migrated} documents from {collection_name}")
    return migrated


def main(dry_run: bool = False, specific_collection: str = None):
    """
    Main migration function

    Args:
        dry_run: If True, scan files but don't insert into database
        specific_collection: If provided, only migrate this collection
    """
    print("=" * 60)
    print("MIGRATE VECTOR STORES TO PGVECTOR")
    print("=" * 60)
    print(f"Database: {DB_NAME}@{DB_HOST}:{DB_PORT}")
    print(f"Mode: {'DRY RUN' if dry_run else 'LIVE'}")
    if specific_collection:
        print(f"Collection: {specific_collection}")
    print("=" * 60)

    # Find all collections
    collections = find_vector_store_collections()

    if not collections:
        print("⚠️  No vector store collections found")
        return

    print(f"\nFound {len(collections)} collections:")
    for name, _, _ in collections:
        print(f"  - {name}")

    # Filter to specific collection if requested
    if specific_collection:
        collections = [c for c in collections if c[0] == specific_collection]
        if not collections:
            print(f"\n❌ Collection '{specific_collection}' not found")
            return

    # Confirm before proceeding
    if not dry_run:
        response = input(f"\nMigrate {len(collections)} collections to pgvector? (yes/no): ")
        if response.lower() != 'yes':
            print("Migration cancelled.")
            return

    # Connect to database
    try:
        conn = get_db_connection()
        print("\n✅ Database connection established")
    except Exception as e:
        print(f"\n❌ Database connection failed: {e}")
        return

    # Migrate each collection
    total_migrated = 0

    for collection_name, vector_store_path, docstore_path in collections:
        # Check if collection already exists
        cursor = conn.cursor()
        cursor.execute("""
            SELECT COUNT(*) FROM vector_documents WHERE collection_name = %s
        """, (collection_name,))
        existing_count = cursor.fetchone()[0]

        if existing_count > 0 and not dry_run:
            print(f"\n⚠️  Collection '{collection_name}' already has {existing_count} documents")
            response = input(f"Delete existing and re-migrate? (yes/no): ")
            if response.lower() == 'yes':
                cursor.execute("""
                    DELETE FROM vector_documents WHERE collection_name = %s
                """, (collection_name,))
                conn.commit()
                print(f"  Deleted {cursor.rowcount} existing documents")
            else:
                print(f"  Skipping {collection_name}")
                continue

        # Migrate collection
        migrated = migrate_collection(
            conn,
            collection_name,
            vector_store_path,
            docstore_path,
            dry_run=dry_run
        )
        total_migrated += migrated

    conn.close()

    print("\n" + "=" * 60)
    print(f"{'✅ DRY RUN COMPLETE!' if dry_run else '✅ MIGRATION COMPLETE!'}")
    print("=" * 60)
    print(f"Total documents migrated: {total_migrated}")
    print(f"Total collections: {len(collections)}")

    if dry_run:
        print("\nRun without --dry-run to perform actual migration:")
        print("  python backend/migrate_vectors_to_pgvector.py")
    else:
        print("\nNext steps:")
        print("1. Test vector retrieval:")
        print("   python backend/pgvector_store.py")
        print("2. Update application code to use pgvector_store module")


if __name__ == '__main__':
    import argparse

    parser = argparse.ArgumentParser(description='Migrate vector stores to pgvector')
    parser.add_argument('--dry-run', action='store_true', help='Scan files but don\'t insert')
    parser.add_argument('--collection', type=str, help='Migrate only this collection')

    args = parser.parse_args()

    main(dry_run=args.dry_run, specific_collection=args.collection)
