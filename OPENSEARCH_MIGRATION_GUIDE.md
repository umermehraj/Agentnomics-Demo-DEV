# Amazon OpenSearch Vector Storage Migration Guide

## Executive Summary

This document outlines a phased approach to migrate the Agentnomics Demo application from its current dual vector storage system (ChromaDB + PostgreSQL pgvector) to **Amazon OpenSearch with vector search capabilities**. The migration leverages OpenSearch's native vector similarity search features, providing better scalability, performance, and AWS ecosystem integration.

**Phase 1 (Priority)**: Migrate ChromaDB (local filesystem) → Amazon OpenSearch Vector Database
**Phase 2 (Optional)**: Migrate pgvector (PostgreSQL) → Amazon OpenSearch Vector Database

---

## Table of Contents

1. [Current Architecture Overview](#current-architecture-overview)
2. [Amazon OpenSearch Vector Capabilities](#amazon-opensearch-vector-capabilities)
3. [Phase 1: ChromaDB to OpenSearch Migration](#phase-1-chromadb-to-opensearch-migration)
4. [Phase 2: pgvector to OpenSearch Migration](#phase-2-pgvector-to-opensearch-migration)
5. [Implementation Strategy](#implementation-strategy)
6. [Code Changes Required](#code-changes-required)
7. [Testing & Validation](#testing--validation)
8. [Rollback & Contingency](#rollback--contingency)
9. [Cost Comparison](#cost-comparison)
10. [FAQ & Troubleshooting](#faq--troubleshooting)

---

## Current Architecture Overview

### Existing Vector Storage Systems

#### 1. ChromaDB (SQL Agent / MetaQuery)
**Location**: `backend/sql_agent/metaquery/vectorstore/chroma_store.py`

- **Purpose**: Stores DDL (Data Definition Language) statements for SQL generation
- **Storage**: Persistent filesystem at `./metaquery_data/{table_name}/`
- **Embedding Model**: OpenAI `text-embedding-3-small`
- **Use Case**: Semantic retrieval of table schemas and DDL statements
- **Collections**: One collection per table (`ddl_{table_name}`)
- **Current Implementation**:
  ```python
  self.chroma_client = chromadb.PersistentClient(path=self.chromadb_path)
  self.embedding_fn = embedding_functions.OpenAIEmbeddingFunction(
      api_key=openai_api_key,
      model_name="text-embedding-3-small"
  )
  ```

**Files Affected**:
- `backend/sql_agent/metaquery/vectorstore/chroma_store.py` (ChromaVectorStore class)
- `backend/sql_agent/metaquery/manager.py` (MetaQueryManager singleton)
- `backend/sql_agent/metaquery/llm/openai_chat.py` (OpenAI LLM integration)

#### 2. PostgreSQL pgvector (Primary Vector Store)
**Location**: `backend/pgvector_store.py`

- **Purpose**: Stores document embeddings for RAG-based retrieval
- **Storage**: PostgreSQL database with pgvector extension
- **Embedding Model**: OpenAI `text-embedding-ada-002` (1536 dimensions)
- **Use Cases**:
  - Document retrieval for chat queries
  - Metadata filtering with JSONB
  - Value-specific vectorization for data discovery
- **Tables**:
  - `vector_documents`: Primary document storage
  - `value_embeddings`: Column value embeddings for semantic matching

**Files Affected**:
- `backend/pgvector_store.py` (Core pgvector functions)
- `backend/models_phase1.py` (VectorDocument model)
- `backend/models_sql.py` (ValueEmbedding model)
- `backend/sql_generation/value_vectorizer.py` (Value vectorization logic)

---

## Amazon OpenSearch Vector Capabilities

### Why OpenSearch for Vectors?

Amazon OpenSearch provides native vector similarity search with the following advantages:

| Feature | Benefit |
|---------|---------|
| **Native Vector Support** | Built-in kNN (k-nearest neighbors) search without external dependencies |
| **Scalability** | Horizontal scaling across cluster nodes |
| **AWS Integration** | VPC isolation, IAM authentication, CloudWatch monitoring |
| **Hybrid Search** | Combine keyword search with vector similarity |
| **Performance** | Optimized indexing algorithms (HNSW, IVF) |
| **Cost Efficiency** | Pay only for what you use; no separate database |
| **High Availability** | Multi-AZ deployment with automatic failover |
| **Full-Text + Vectors** | Single index for both text and semantic search |

### OpenSearch Vector Search Features

OpenSearch supports:
- **Dense Vector Fields**: Store embeddings natively
- **k-NN Query Syntax**: Built-in similarity search
- **Multiple Distance Metrics**: L2, cosine similarity, inner product
- **Approximate Search**: HNSW algorithm for fast retrieval at scale
- **Filtering**: Combine vector search with BM25 text search
- **Nested Fields**: Support for complex metadata structures

---

## Phase 1: ChromaDB to OpenSearch Migration

### Overview

ChromaDB currently stores DDL statements for SQL table schema retrieval. This is the primary migration target because:
- Filesystem storage is not production-ready
- ChromaDB lacks enterprise features (backups, HA)
- OpenSearch provides better schema search with text + vector hybrid queries

### Step 1: AWS Setup

#### 1.1 Create OpenSearch Domain

**AWS Console Steps**:
1. Go to **Amazon OpenSearch Service** → **Create domain**
2. **Domain Configuration**:
   - Domain name: `agentnomics-vectors` (or your preference)
   - OpenSearch version: **2.9** or latest
   - Availability zones: **3-AZ** (for production)
   - Instance type: `t3.small.search` (minimum for testing)
   - Data nodes: **3** (for HA)

3. **Advanced Options**:
   - Enable fine-grained access control
   - Create master user with strong password
   - Enable encryption at rest
   - Enable node-to-node encryption
   - Enable HTTPS (required for vector search)

4. **Access Policy**:
   ```json
   {
     "Statement": [
       {
         "Effect": "Allow",
         "Principal": {
           "AWS": "arn:aws:iam::YOUR_ACCOUNT_ID:role/YOUR_APP_ROLE"
         },
         "Action": "es:*",
         "Resource": "arn:aws:es:us-east-1:YOUR_ACCOUNT_ID:domain/agentnomics-vectors/*"
       }
     ]
   }
   ```

5. **Take note of the domain endpoint** (e.g., `https://agentnomics-vectors-xxxxx.us-east-1.es.amazonaws.com`)

#### 1.2 Create DDL Vector Index

After domain is active, create the vector index for DDL storage:

```bash
# Set environment variables
export OPENSEARCH_ENDPOINT="https://agentnomics-vectors-xxxxx.us-east-1.es.amazonaws.com"
export OPENSEARCH_USER="admin"
export OPENSEARCH_PASSWORD="your_password"
export TABLE_NAME="your_table"

# Create DDL index for a specific table
curl -X PUT \
  -u "${OPENSEARCH_USER}:${OPENSEARCH_PASSWORD}" \
  "${OPENSEARCH_ENDPOINT}/ddl_${TABLE_NAME}" \
  -H "Content-Type: application/json" \
  -d '{
    "settings": {
      "index": {
        "number_of_shards": 1,
        "number_of_replicas": 2,
        "knn": true,
        "knn.algo_param.ef_construction": 128
      }
    },
    "mappings": {
      "properties": {
        "ddl_text": {
          "type": "text"
        },
        "ddl_embedding": {
          "type": "knn_vector",
          "dimension": 1536,
          "method": {
            "name": "hnsw",
            "space_type": "cosinesimil",
            "engine": "nmslib",
            "parameters": {
              "ef_construction": 128,
              "m": 24
            }
          }
        },
        "table_name": {
          "type": "keyword"
        },
        "created_at": {
          "type": "date"
        },
        "metadata": {
          "type": "nested",
          "properties": {
            "column_name": {
              "type": "keyword"
            },
            "data_type": {
              "type": "keyword"
            }
          }
        }
      }
    }
  }'
```

**Index Mapping Explanation**:
- `ddl_embedding`: Vector field (1536 dimensions matching text-embedding-3-small)
- `knn_vector`: OpenSearch's vector type
- `HNSW`: Hierarchical Navigable Small World algorithm (fast approximate search)
- `cosinesimil`: Cosine similarity metric
- `metadata`: Nested for filtering by column details

### Step 2: Create Python OpenSearch Client

Create a new module: `backend/opensearch_store.py`

```python
"""
OpenSearch vector storage module for Agentnomics
Replaces ChromaDB for DDL and pgvector for document storage
"""

from opensearchpy import OpenSearch, RequestsHttpConnection
from opensearchpy.connection.http_urllib3 import Urllib3Connection
from opensearchpy.auth import AWSV4SignerAuth
from opensearchpy import helpers
import json
import os
from typing import List, Dict, Optional, Tuple
from datetime import datetime
from uuid import uuid4
import requests
from requests.auth import HTTPBasicAuth
import numpy as np

class OpenSearchVectorStore:
    """
    Vector storage client for Amazon OpenSearch
    Supports both DDL retrieval (Phase 1) and document storage (Phase 2)
    """

    def __init__(
        self,
        endpoint: str = None,
        username: str = None,
        password: str = None,
        region: str = "us-east-1",
        aws_access_key: str = None,
        aws_secret_key: str = None,
        use_aws_auth: bool = False
    ):
        """
        Initialize OpenSearch client

        Args:
            endpoint: OpenSearch domain endpoint (e.g., https://domain.region.es.amazonaws.com)
            username: Master username (if not using AWS IAM)
            password: Master password (if not using AWS IAM)
            region: AWS region for service
            aws_access_key: AWS access key for IAM auth
            aws_secret_key: AWS secret key for IAM auth
            use_aws_auth: Use AWS IAM authentication instead of basic auth
        """
        self.endpoint = endpoint or os.getenv('OPENSEARCH_ENDPOINT')
        self.region = region

        if not self.endpoint:
            raise ValueError("OPENSEARCH_ENDPOINT must be set")

        # Authentication setup
        if use_aws_auth:
            from botocore.auth import SigV4Auth
            from botocore.awsrequest import AWSRequest

            credentials = {
                'access_key': aws_access_key or os.getenv('AWS_ACCESS_KEY_ID'),
                'secret_key': aws_secret_key or os.getenv('AWS_SECRET_ACCESS_KEY'),
            }
            self.client = OpenSearch(
                hosts=[self.endpoint],
                http_auth=AWSV4SignerAuth(credentials, region, 'es'),
                use_ssl=True,
                verify_certs=True,
                connection_class=Urllib3Connection
            )
        else:
            # Basic auth (local development or non-AWS OpenSearch)
            username = username or os.getenv('OPENSEARCH_USER', 'admin')
            password = password or os.getenv('OPENSEARCH_PASSWORD')

            if not password:
                raise ValueError("OPENSEARCH_PASSWORD must be set for basic auth")

            self.client = OpenSearch(
                hosts=[self.endpoint],
                http_auth=(username, password),
                use_ssl=True,
                verify_certs=False,  # May need to adjust for production
                connection_class=Urllib3Connection
            )

        # OpenAI for embeddings (keep existing integration)
        import openai
        self.openai_client = openai.OpenAI(api_key=os.getenv('OPENAI_API_KEY'))

    def create_ddl_index(self, table_name: str, force: bool = False) -> bool:
        """
        Create an OpenSearch index for DDL storage

        Args:
            table_name: Name of the table
            force: If True, delete existing index first

        Returns:
            True if successful
        """
        index_name = f"ddl_{table_name.lower()}"

        if self.client.indices.exists(index=index_name) and force:
            self.client.indices.delete(index=index_name)

        if self.client.indices.exists(index=index_name):
            return True

        index_body = {
            "settings": {
                "index": {
                    "number_of_shards": 1,
                    "number_of_replicas": 2,
                    "knn": True,
                    "knn.algo_param.ef_construction": 128
                }
            },
            "mappings": {
                "properties": {
                    "ddl_text": {
                        "type": "text",
                        "analyzer": "standard"
                    },
                    "ddl_embedding": {
                        "type": "knn_vector",
                        "dimension": 1536,
                        "method": {
                            "name": "hnsw",
                            "space_type": "cosinesimil",
                            "engine": "nmslib",
                            "parameters": {
                                "ef_construction": 128,
                                "m": 24
                            }
                        }
                    },
                    "table_name": {
                        "type": "keyword"
                    },
                    "created_at": {
                        "type": "date"
                    },
                    "updated_at": {
                        "type": "date"
                    },
                    "metadata": {
                        "type": "nested",
                        "properties": {
                            "column_name": {"type": "keyword"},
                            "data_type": {"type": "keyword"},
                            "constraint": {"type": "text"}
                        }
                    }
                }
            }
        }

        response = self.client.indices.create(index=index_name, body=index_body)
        return response.get('acknowledged', False)

    def add_ddl(
        self,
        table_name: str,
        ddl_statement: str,
        metadata: Optional[Dict] = None,
        upsert: bool = True
    ) -> str:
        """
        Add or update a DDL statement

        Args:
            table_name: Name of the table
            ddl_statement: SQL DDL statement (CREATE TABLE, ALTER TABLE, etc.)
            metadata: Optional metadata (column details, constraints, etc.)
            upsert: If True, update if document exists

        Returns:
            Document ID
        """
        index_name = f"ddl_{table_name.lower()}"

        # Ensure index exists
        if not self.client.indices.exists(index=index_name):
            self.create_ddl_index(table_name)

        # Generate embedding
        embedding = self._get_embedding(ddl_statement)

        doc_id = str(uuid4())
        document = {
            "ddl_text": ddl_statement,
            "ddl_embedding": embedding,
            "table_name": table_name,
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": datetime.utcnow().isoformat(),
            "metadata": metadata or {}
        }

        if upsert:
            self.client.index(index=index_name, id=doc_id, body=document)
        else:
            # Create only if doesn't exist
            response = self.client.index(
                index=index_name,
                id=doc_id,
                body=document,
                if_primary_term=0,
                if_seq_no=0
            )

        return doc_id

    def get_related_ddl(
        self,
        table_name: str,
        query_text: str,
        limit: int = 5,
        threshold: float = 0.0
    ) -> List[Dict]:
        """
        Retrieve related DDL statements using semantic similarity

        Args:
            table_name: Name of the table
            query_text: Query text to find similar DDL statements
            limit: Maximum number of results
            threshold: Minimum similarity score (0-1)

        Returns:
            List of matching DDL documents with scores
        """
        index_name = f"ddl_{table_name.lower()}"

        if not self.client.indices.exists(index=index_name):
            return []

        # Generate query embedding
        query_embedding = self._get_embedding(query_text)

        # Build k-NN query with filters
        search_query = {
            "size": limit,
            "query": {
                "knn": {
                    "ddl_embedding": {
                        "vector": query_embedding,
                        "k": limit
                    }
                }
            }
        }

        results = self.client.search(index=index_name, body=search_query)

        documents = []
        for hit in results['hits']['hits']:
            score = hit['_score']

            # Apply threshold filtering (OpenSearch scores vary)
            if score >= threshold:
                doc = hit['_source']
                doc['_id'] = hit['_id']
                doc['_score'] = score
                documents.append(doc)

        return documents

    def create_document_index(
        self,
        index_name: str = "documents",
        force: bool = False
    ) -> bool:
        """
        Create index for document storage (Phase 2)

        Args:
            index_name: Name of the index
            force: If True, delete existing index first

        Returns:
            True if successful
        """
        if self.client.indices.exists(index=index_name) and force:
            self.client.indices.delete(index=index_name)

        if self.client.indices.exists(index=index_name):
            return True

        index_body = {
            "settings": {
                "index": {
                    "number_of_shards": 2,
                    "number_of_replicas": 2,
                    "knn": True,
                    "knn.algo_param.ef_construction": 256
                }
            },
            "mappings": {
                "properties": {
                    "content": {
                        "type": "text"
                    },
                    "embedding": {
                        "type": "knn_vector",
                        "dimension": 1536,
                        "method": {
                            "name": "hnsw",
                            "space_type": "cosinesimil",
                            "engine": "nmslib",
                            "parameters": {
                                "ef_construction": 256,
                                "m": 24
                            }
                        }
                    },
                    "collection_name": {
                        "type": "keyword"
                    },
                    "doc_type": {
                        "type": "keyword"
                    },
                    "metadata": {
                        "type": "object",
                        "enabled": True
                    },
                    "created_at": {
                        "type": "date"
                    },
                    "updated_at": {
                        "type": "date"
                    }
                }
            }
        }

        response = self.client.indices.create(index=index_name, body=index_body)
        return response.get('acknowledged', False)

    def store_documents(
        self,
        collection_name: str,
        documents: List[Dict],
        index_name: str = "documents",
        batch_size: int = 100
    ) -> int:
        """
        Store documents with embeddings

        Args:
            collection_name: Collection identifier
            documents: List of documents with 'content' key
            index_name: OpenSearch index name
            batch_size: Batch size for bulk indexing

        Returns:
            Number of documents stored
        """
        if not self.client.indices.exists(index=index_name):
            self.create_document_index(index_name)

        actions = []
        count = 0

        for doc in documents:
            content = doc.get('content') or doc.get('text')
            if not content:
                continue

            # Generate embedding
            embedding = self._get_embedding(content)

            action = {
                "_index": index_name,
                "_id": doc.get('_id', str(uuid4())),
                "_source": {
                    "content": content,
                    "embedding": embedding,
                    "collection_name": collection_name,
                    "doc_type": doc.get('doc_type', 'chunk'),
                    "metadata": doc.get('metadata', {}),
                    "created_at": datetime.utcnow().isoformat(),
                    "updated_at": datetime.utcnow().isoformat()
                }
            }

            actions.append(action)
            count += 1

            # Bulk index in batches
            if len(actions) >= batch_size:
                helpers.bulk(self.client, actions)
                actions = []

        # Final batch
        if actions:
            helpers.bulk(self.client, actions)

        return count

    def search_documents(
        self,
        query: str,
        collection_name: Optional[str] = None,
        doc_type: Optional[str] = None,
        limit: int = 10,
        threshold: float = 0.0,
        index_name: str = "documents",
        use_hybrid: bool = False
    ) -> List[Dict]:
        """
        Search documents using semantic similarity

        Args:
            query: Search query
            collection_name: Filter by collection (optional)
            doc_type: Filter by document type (optional)
            limit: Maximum results
            threshold: Minimum similarity score
            index_name: OpenSearch index name
            use_hybrid: Use hybrid search (BM25 + vector)

        Returns:
            List of matching documents
        """
        if not self.client.indices.exists(index=index_name):
            return []

        query_embedding = self._get_embedding(query)

        # Build filter
        filters = []
        if collection_name:
            filters.append({"term": {"collection_name": collection_name}})
        if doc_type:
            filters.append({"term": {"doc_type": doc_type}})

        if use_hybrid:
            # Hybrid: BM25 text search + vector similarity
            search_query = {
                "size": limit,
                "query": {
                    "bool": {
                        "should": [
                            {
                                "multi_match": {
                                    "query": query,
                                    "fields": ["content^2", "metadata"]
                                }
                            },
                            {
                                "knn": {
                                    "embedding": {
                                        "vector": query_embedding,
                                        "k": limit
                                    }
                                }
                            }
                        ],
                        "filter": filters if filters else None
                    }
                }
            }
        else:
            # Vector-only search
            search_query = {
                "size": limit,
                "query": {
                    "knn": {
                        "embedding": {
                            "vector": query_embedding,
                            "k": limit
                        }
                    }
                }
            }

            if filters:
                search_query["query"] = {
                    "bool": {
                        "must": {"knn": {"embedding": {"vector": query_embedding, "k": limit}}},
                        "filter": filters
                    }
                }

        results = self.client.search(index=index_name, body=search_query)

        documents = []
        for hit in results['hits']['hits']:
            score = hit['_score']
            if score >= threshold:
                doc = hit['_source']
                doc['_id'] = hit['_id']
                doc['_score'] = score
                documents.append(doc)

        return documents

    def delete_collection(
        self,
        collection_name: str,
        index_name: str = "documents"
    ) -> int:
        """
        Delete all documents in a collection

        Args:
            collection_name: Collection to delete
            index_name: OpenSearch index name

        Returns:
            Number of documents deleted
        """
        query = {
            "query": {
                "term": {"collection_name": collection_name}
            }
        }

        response = self.client.delete_by_query(index=index_name, body=query)
        return response.get('deleted', 0)

    def health_check(self) -> Dict:
        """
        Check OpenSearch cluster health

        Returns:
            Cluster health status
        """
        return self.client.cluster.health()

    def _get_embedding(self, text: str) -> List[float]:
        """
        Generate embedding using OpenAI API

        Args:
            text: Text to embed

        Returns:
            Embedding vector (list of floats)
        """
        response = self.openai_client.embeddings.create(
            input=text,
            model="text-embedding-3-small"  # Matches ChromaDB implementation
        )
        return response.data[0].embedding


# Migration utility functions
def migrate_chromadb_to_opensearch(
    chromadb_path: str,
    table_name: str,
    opensearch_store: OpenSearchVectorStore,
    batch_size: int = 100
) -> int:
    """
    Migrate DDL statements from ChromaDB to OpenSearch

    Args:
        chromadb_path: Path to ChromaDB persistent storage
        table_name: Table name for the index
        opensearch_store: OpenSearchVectorStore instance
        batch_size: Batch size for migration

    Returns:
        Number of documents migrated
    """
    import chromadb

    # Connect to ChromaDB
    chroma_client = chromadb.PersistentClient(path=chromadb_path)
    collection = chroma_client.get_collection(name=f"ddl_{table_name}")

    # Get all documents from ChromaDB
    all_docs = collection.get(include=["embeddings", "documents", "metadatas"])

    count = 0
    for i, doc_id in enumerate(all_docs["ids"]):
        ddl_text = all_docs["documents"][i]
        metadata = all_docs["metadatas"][i] if all_docs["metadatas"] else {}

        opensearch_store.add_ddl(
            table_name=table_name,
            ddl_statement=ddl_text,
            metadata=metadata
        )

        count += 1
        if count % batch_size == 0:
            print(f"Migrated {count} documents...")

    return count


def migrate_pgvector_to_opensearch(
    db_connection,
    opensearch_store: OpenSearchVectorStore,
    collection_name: Optional[str] = None,
    batch_size: int = 100,
    index_name: str = "documents"
) -> int:
    """
    Migrate documents from PostgreSQL pgvector to OpenSearch

    Args:
        db_connection: SQLAlchemy database connection
        opensearch_store: OpenSearchVectorStore instance
        collection_name: Specific collection to migrate (optional)
        batch_size: Batch size for migration
        index_name: Target OpenSearch index

    Returns:
        Number of documents migrated
    """
    from backend.models_phase1 import VectorDocument

    query = VectorDocument.query
    if collection_name:
        query = query.filter_by(collection_name=collection_name)

    count = 0
    batch = []

    for doc in query.all():
        batch.append({
            "_id": str(doc.id),
            "content": doc.content,
            "doc_type": doc.doc_type,
            "metadata": doc.doc_metadata,
            "_source": {
                "content": doc.content,
                "embedding": doc.embedding,
                "collection_name": doc.collection_name,
                "doc_type": doc.doc_type,
                "metadata": doc.doc_metadata,
                "created_at": doc.created_at.isoformat(),
                "updated_at": doc.created_at.isoformat()
            }
        })

        count += 1

        if len(batch) >= batch_size:
            opensearch_store.store_documents(
                collection_name=collection_name or "migrated",
                documents=batch,
                index_name=index_name
            )
            batch = []
            print(f"Migrated {count} documents...")

    # Final batch
    if batch:
        opensearch_store.store_documents(
            collection_name=collection_name or "migrated",
            documents=batch,
            index_name=index_name
        )

    return count
```

### Step 3: Update ChromaVectorStore to use OpenSearch

Modify `backend/sql_agent/metaquery/vectorstore/chroma_store.py`:

```python
"""
DDL Vector Store - Now using Amazon OpenSearch
Migrated from ChromaDB to support enterprise deployment
"""

import os
from typing import List, Dict, Optional
from backend.opensearch_store import OpenSearchVectorStore


class ChromaVectorStore:
    """
    DDL Vector Store wrapper - maintains backward compatibility
    while using OpenSearch as backend instead of ChromaDB
    """

    def __init__(
        self,
        table_name: str,
        openai_api_key: str = None,
        opensearch_endpoint: str = None
    ):
        """
        Initialize vector store

        Args:
            table_name: Name of the table
            openai_api_key: OpenAI API key for embeddings
            opensearch_endpoint: OpenSearch domain endpoint
        """
        self.table_name = table_name
        self.openai_api_key = openai_api_key or os.getenv('OPENAI_API_KEY')

        # Initialize OpenSearch client
        self.store = OpenSearchVectorStore(
            endpoint=opensearch_endpoint or os.getenv('OPENSEARCH_ENDPOINT'),
            username=os.getenv('OPENSEARCH_USER'),
            password=os.getenv('OPENSEARCH_PASSWORD'),
            use_aws_auth=os.getenv('USE_AWS_AUTH', 'false').lower() == 'true'
        )

        # Ensure index exists
        self.store.create_ddl_index(table_name)

    def add_ddl(
        self,
        ddl_statement: str,
        metadata: Optional[Dict] = None
    ) -> str:
        """
        Add DDL statement (wrapper for backward compatibility)

        Args:
            ddl_statement: SQL DDL statement
            metadata: Optional metadata

        Returns:
            Document ID
        """
        return self.store.add_ddl(
            table_name=self.table_name,
            ddl_statement=ddl_statement,
            metadata=metadata
        )

    def get_related_ddl(
        self,
        query_text: str,
        limit: int = 5
    ) -> List[Dict]:
        """
        Get related DDL statements (wrapper for backward compatibility)

        Args:
            query_text: Query text
            limit: Maximum results

        Returns:
            List of related DDL statements
        """
        results = self.store.get_related_ddl(
            table_name=self.table_name,
            query_text=query_text,
            limit=limit
        )

        # Convert to ChromaDB-compatible format
        return [
            {
                'id': doc.get('_id'),
                'document': doc.get('ddl_text'),
                'metadata': doc.get('metadata'),
                'distance': 1 - doc.get('_score', 0)  # Convert similarity to distance
            }
            for doc in results
        ]
```

### Step 4: Update Environment Configuration

Add to `.env`:

```bash
# Amazon OpenSearch Configuration
OPENSEARCH_ENDPOINT=https://agentnomics-vectors-xxxxx.us-east-1.es.amazonaws.com
OPENSEARCH_USER=admin
OPENSEARCH_PASSWORD=your_secure_password

# Or use AWS IAM authentication (recommended for production)
USE_AWS_AUTH=true
AWS_ACCESS_KEY_ID=your_access_key
AWS_SECRET_ACCESS_KEY=your_secret_key

# Embedding Configuration (keep existing)
OPENAI_API_KEY=your_openai_key
```

### Step 5: Update MetaQueryManager

Modify `backend/sql_agent/metaquery/manager.py` to use OpenSearch:

```python
"""
MetaQuery Manager - handles DDL vector store lifecycle
Updated to use OpenSearch backend
"""

from backend.opensearch_store import OpenSearchVectorStore
import os
from typing import Dict, Optional


class MetaQueryManager:
    """
    Manages DDL vector stores for different tables
    Uses OpenSearch for storage instead of ChromaDB
    """

    _instances: Dict[str, OpenSearchVectorStore] = {}

    @classmethod
    def get_for_table(cls, table_name: str) -> OpenSearchVectorStore:
        """
        Get or create OpenSearch vector store for a table

        Args:
            table_name: Name of the table

        Returns:
            OpenSearchVectorStore instance
        """
        if table_name not in cls._instances:
            cls._instances[table_name] = OpenSearchVectorStore(
                endpoint=os.getenv('OPENSEARCH_ENDPOINT'),
                username=os.getenv('OPENSEARCH_USER'),
                password=os.getenv('OPENSEARCH_PASSWORD'),
                use_aws_auth=os.getenv('USE_AWS_AUTH', 'false').lower() == 'true'
            )
            # Ensure DDL index exists
            cls._instances[table_name].create_ddl_index(table_name)

        return cls._instances[table_name]

    @classmethod
    def create_for_table(cls, table_name: str) -> OpenSearchVectorStore:
        """
        Force create new OpenSearch store for a table

        Args:
            table_name: Name of the table

        Returns:
            OpenSearchVectorStore instance
        """
        store = OpenSearchVectorStore(
            endpoint=os.getenv('OPENSEARCH_ENDPOINT'),
            username=os.getenv('OPENSEARCH_USER'),
            password=os.getenv('OPENSEARCH_PASSWORD'),
            use_aws_auth=os.getenv('USE_AWS_AUTH', 'false').lower() == 'true'
        )
        store.create_ddl_index(table_name, force=True)
        cls._instances[table_name] = store
        return store

    @classmethod
    def list_tables(cls) -> List[str]:
        """
        List all tables with DDL indices in OpenSearch

        Returns:
            List of table names
        """
        store = OpenSearchVectorStore(
            endpoint=os.getenv('OPENSEARCH_ENDPOINT'),
            username=os.getenv('OPENSEARCH_USER'),
            password=os.getenv('OPENSEARCH_PASSWORD'),
            use_aws_auth=os.getenv('USE_AWS_AUTH', 'false').lower() == 'true'
        )

        # List all indices starting with "ddl_"
        indices = store.client.indices.get(index="ddl_*")
        return [idx.replace("ddl_", "") for idx in indices.keys()]
```

### Step 6: Test Phase 1 Migration

Create test script: `backend/test_opensearch_ddl.py`

```python
"""
Test script for OpenSearch DDL migration
Validates Phase 1 functionality
"""

import os
import sys
from opensearch_store import OpenSearchVectorStore

def test_ddl_migration():
    """Test DDL storage and retrieval"""

    # Initialize store
    store = OpenSearchVectorStore(
        endpoint=os.getenv('OPENSEARCH_ENDPOINT'),
        username=os.getenv('OPENSEARCH_USER'),
        password=os.getenv('OPENSEARCH_PASSWORD')
    )

    table_name = "test_table"

    # Create index
    print(f"Creating DDL index for {table_name}...")
    assert store.create_ddl_index(table_name, force=True)

    # Add DDL statements
    print("Adding DDL statements...")
    ddl_statements = [
        "CREATE TABLE customers (id INT PRIMARY KEY, name VARCHAR(100))",
        "ALTER TABLE customers ADD COLUMN email VARCHAR(255)",
        "CREATE INDEX idx_customer_name ON customers(name)"
    ]

    for ddl in ddl_statements:
        doc_id = store.add_ddl(
            table_name=table_name,
            ddl_statement=ddl,
            metadata={"statement_type": "ddl"}
        )
        print(f"  Added: {doc_id}")

    # Search for related DDL
    print("\nSearching for related DDL statements...")
    query = "add column to customer table"
    results = store.get_related_ddl(
        table_name=table_name,
        query_text=query,
        limit=3
    )

    print(f"Found {len(results)} related statements:")
    for i, doc in enumerate(results, 1):
        print(f"  {i}. {doc['ddl_text'][:80]}... (score: {doc['_score']:.3f})")

    # Health check
    print("\nCluster health:")
    health = store.health_check()
    print(f"  Status: {health['status']}")
    print(f"  Active shards: {health['active_shards']}")

    print("\n✅ Phase 1 DDL migration test passed!")

if __name__ == "__main__":
    test_ddl_migration()
```

Run test:

```bash
cd backend
python test_opensearch_ddl.py
```

---

## Phase 2: pgvector to OpenSearch Migration

### Overview

Phase 2 migrates the primary vector document storage from PostgreSQL pgvector to OpenSearch. This is optional but recommended for unified vector management.

**Files Affected**:
- `backend/pgvector_store.py` → Replace with OpenSearch wrapper
- `backend/models_phase1.py` → Remove VectorDocument model
- `backend/models_sql.py` → Remove ValueEmbedding model
- `backend/sql_generation/value_vectorizer.py` → Update to use OpenSearch

### Step 1: Create Document Wrapper

Update `backend/pgvector_store.py`:

```python
"""
Document vector storage - migrated to Amazon OpenSearch
Provides backward-compatible API while using OpenSearch as backend
"""

import os
from typing import List, Dict, Optional
from backend.opensearch_store import OpenSearchVectorStore


class VectorDocumentStore:
    """
    Backward-compatible wrapper for document vector storage
    Now uses OpenSearch instead of pgvector
    """

    def __init__(self, index_name: str = "documents"):
        self.index_name = index_name
        self.store = OpenSearchVectorStore(
            endpoint=os.getenv('OPENSEARCH_ENDPOINT'),
            username=os.getenv('OPENSEARCH_USER'),
            password=os.getenv('OPENSEARCH_PASSWORD'),
            use_aws_auth=os.getenv('USE_AWS_AUTH', 'false').lower() == 'true'
        )
        self.store.create_document_index(index_name)

    def store_documents(
        self,
        collection_name: str,
        documents: List[Dict],
        doc_type: str = "chunk",
        batch_size: int = 100
    ) -> int:
        """Store documents (wrapper for backward compatibility)"""
        # Enrich documents with doc_type
        enriched_docs = [
            {**doc, "doc_type": doc.get("doc_type", doc_type)}
            for doc in documents
        ]

        return self.store.store_documents(
            collection_name=collection_name,
            documents=enriched_docs,
            index_name=self.index_name,
            batch_size=batch_size
        )

    def search_documents(
        self,
        query: str,
        collection_name: Optional[str] = None,
        doc_type: Optional[str] = None,
        limit: int = 10,
        use_hybrid: bool = True
    ) -> List[Dict]:
        """Search documents (wrapper for backward compatibility)"""
        return self.store.search_documents(
            query=query,
            collection_name=collection_name,
            doc_type=doc_type,
            limit=limit,
            index_name=self.index_name,
            use_hybrid=use_hybrid
        )

    def delete_collection(self, collection_name: str) -> int:
        """Delete a collection"""
        return self.store.delete_collection(
            collection_name=collection_name,
            index_name=self.index_name
        )

    def get_collection_stats(self, collection_name: str) -> Dict:
        """Get collection statistics"""
        query = {
            "query": {"term": {"collection_name": collection_name}},
            "aggs": {
                "doc_type_count": {"terms": {"field": "doc_type"}},
                "total_size": {"sum": {"field": "content"}}
            }
        }

        response = self.store.client.search(
            index=self.index_name,
            body=query,
            size=0
        )

        return {
            "total_documents": response['hits']['total']['value'],
            "doc_types": response['aggregations']['doc_type_count'],
            "created_at": response['hits']['hits'][0]['_source']['created_at'] if response['hits']['hits'] else None
        }

    def list_collections(self) -> List[str]:
        """List all collections"""
        query = {
            "aggs": {
                "collections": {
                    "terms": {
                        "field": "collection_name",
                        "size": 10000
                    }
                }
            }
        }

        response = self.store.client.search(
            index=self.index_name,
            body=query,
            size=0
        )

        return [
            bucket['key']
            for bucket in response['aggregations']['collections']['buckets']
        ]


# Global instance
_store_instance = None


def get_vector_store(index_name: str = "documents") -> VectorDocumentStore:
    """Get or create global vector store instance"""
    global _store_instance
    if _store_instance is None:
        _store_instance = VectorDocumentStore(index_name)
    return _store_instance


# Backward-compatible module functions
def store_documents(
    collection_name: str,
    documents: List[Dict],
    doc_type: str = "chunk",
    batch_size: int = 100
) -> int:
    """Store documents"""
    return get_vector_store().store_documents(
        collection_name=collection_name,
        documents=documents,
        doc_type=doc_type,
        batch_size=batch_size
    )


def search_documents(
    query: str,
    collection_name: Optional[str] = None,
    doc_type: Optional[str] = None,
    limit: int = 10,
    use_hybrid: bool = True
) -> List[Dict]:
    """Search documents"""
    return get_vector_store().search_documents(
        query=query,
        collection_name=collection_name,
        doc_type=doc_type,
        limit=limit,
        use_hybrid=use_hybrid
    )


def delete_collection(collection_name: str) -> int:
    """Delete collection"""
    return get_vector_store().delete_collection(collection_name)
```

### Step 2: Migrate Data

Create migration script: `backend/migrate_pgvector_to_opensearch.py`

```python
"""
Migration script: PostgreSQL pgvector → Amazon OpenSearch
Handles full data migration with progress tracking
"""

import os
import sys
from datetime import datetime
from backend.opensearch_store import OpenSearchVectorStore, migrate_pgvector_to_opensearch
from backend.database import get_db_session


def main():
    print("=" * 80)
    print("PostgreSQL pgvector → Amazon OpenSearch Migration")
    print("=" * 80)

    # Validate prerequisites
    endpoint = os.getenv('OPENSEARCH_ENDPOINT')
    if not endpoint:
        print("❌ Error: OPENSEARCH_ENDPOINT not set")
        sys.exit(1)

    print(f"\n🔗 Connecting to OpenSearch: {endpoint}")
    store = OpenSearchVectorStore(
        endpoint=endpoint,
        username=os.getenv('OPENSEARCH_USER'),
        password=os.getenv('OPENSEARCH_PASSWORD'),
        use_aws_auth=os.getenv('USE_AWS_AUTH', 'false').lower() == 'true'
    )

    # Health check
    health = store.health_check()
    print(f"✅ Cluster Status: {health['status']}")

    # Create document index
    print("\n📑 Creating OpenSearch document index...")
    store.create_document_index(index_name="documents", force=False)

    # Get database session
    db = get_db_session()

    print("\n📤 Migrating documents from PostgreSQL pgvector...")
    print("(This may take a while depending on document count)")

    start_time = datetime.now()
    count = migrate_pgvector_to_opensearch(
        db_connection=db,
        opensearch_store=store,
        batch_size=100
    )
    elapsed = (datetime.now() - start_time).total_seconds()

    print(f"\n✅ Migration complete!")
    print(f"   Documents migrated: {count}")
    print(f"   Time elapsed: {elapsed:.1f} seconds")
    print(f"   Rate: {count / elapsed:.1f} docs/sec")

    # Verify migration
    print("\n🔍 Verifying migration...")
    collections = store.list_collections()
    print(f"   Collections in OpenSearch: {len(collections)}")
    for collection in collections[:5]:
        stats = store.client.count(
            index="documents",
            body={"query": {"term": {"collection_name": collection}}}
        )
        print(f"     - {collection}: {stats['count']} documents")

    print("\n✨ Migration successful!")


if __name__ == "__main__":
    main()
```

Run migration:

```bash
cd backend
python migrate_pgvector_to_opensearch.py
```

### Step 3: Update Value Vectorizer

Modify `backend/sql_generation/value_vectorizer.py` to use OpenSearch:

```python
# Update imports
from backend.opensearch_store import OpenSearchVectorStore

# In VectorValueStore class:
def __init__(self):
    self.store = OpenSearchVectorStore(
        endpoint=os.getenv('OPENSEARCH_ENDPOINT'),
        username=os.getenv('OPENSEARCH_USER'),
        password=os.getenv('OPENSEARCH_PASSWORD')
    )
    self.store.create_document_index(index_name="value_vectors")

def search_similar_values(self, value, column_name, dataset_id, limit=5):
    """Search for similar values in OpenSearch"""
    return self.store.search_documents(
        query=f"{value} (in {column_name})",
        collection_name=f"dataset_{dataset_id}",
        doc_type="value",
        limit=limit,
        use_hybrid=True
    )
```

---

## Implementation Strategy

### Migration Approach: Parallel Systems

Rather than a "big bang" migration, use parallel systems:

1. **Week 1**: Deploy OpenSearch in parallel with existing systems
2. **Week 2**: Migrate ChromaDB data (Phase 1), keep pgvector active
3. **Week 3**: Dual-write mode (writes go to both systems)
4. **Week 4**: Cut over to OpenSearch, monitor, keep pgvector backup for 30 days
5. **Week 5**: After validation, decommission pgvector

### Environment Strategy

```bash
# Development: Use local OpenSearch Docker
docker run -p 9200:9200 -e "OPENSEARCH_JAVA_OPTS=-Xms512m -Xmx512m" opensearchproject/opensearch:latest

# Staging: Use AWS OpenSearch domain
OPENSEARCH_ENDPOINT=https://agentnomics-staging-xxxxx.us-west-2.es.amazonaws.com

# Production: Use AWS OpenSearch domain with HA
OPENSEARCH_ENDPOINT=https://agentnomics-prod-xxxxx.us-east-1.es.amazonaws.com
```

---

## Code Changes Required

### Summary of File Changes

| Phase | File | Change | Complexity |
|-------|------|--------|------------|
| 1 | `backend/opensearch_store.py` | **Create new** | Medium |
| 1 | `backend/sql_agent/metaquery/vectorstore/chroma_store.py` | Update to use OpenSearch | Low |
| 1 | `backend/sql_agent/metaquery/manager.py` | Update for OpenSearch | Low |
| 2 | `backend/pgvector_store.py` | Create wrapper class | Low |
| 2 | `backend/models_phase1.py` | Remove VectorDocument (optional) | Low |
| 2 | `backend/models_sql.py` | Remove ValueEmbedding (optional) | Low |
| 2 | `backend/sql_generation/value_vectorizer.py` | Update to use OpenSearch | Medium |
| All | `.env` | Add OpenSearch config | Trivial |
| All | `backend/requirements.txt` | Add opensearch-py | Trivial |

### Dependencies to Add

```bash
# Add to requirements.txt
opensearch-py>=2.0.0
opensearch-dsl-py>=2.0.0
opensearchpy-knn>=0.0.0  # Optional: KNN utilities
```

Install:

```bash
pip install opensearch-py opensearch-dsl-py
```

---

## Testing & Validation

### Phase 1 Test Plan

1. **Unit Tests**: Vector storage operations
   ```bash
   pytest backend/test_opensearch_ddl.py
   ```

2. **Integration Tests**: DDL retrieval in SQL generation
   ```bash
   pytest backend/sql_generation/test_ddl_retrieval.py
   ```

3. **Performance Tests**: Latency and throughput
   ```python
   # Measure query latency
   # Compare ChromaDB vs OpenSearch response times
   ```

4. **Data Integrity**: Verify migration completeness
   ```bash
   # Count documents in both systems
   # Validate embedding vectors
   ```

### Phase 2 Test Plan

1. **Document storage** and retrieval
2. **Hybrid search** (text + vector)
3. **Metadata filtering**
4. **Collection management**
5. **Batch operations**

---

## Rollback & Contingency

### Rollback Procedure

**If Phase 1 fails**:
1. Keep ChromaDB index active
2. Update `chroma_store.py` to revert to ChromaDB backend
3. Restart services: `python server.py`

**If Phase 2 fails**:
1. Keep pgvector active and populated
2. Update `pgvector_store.py` to use PostgreSQL backend
3. Restart services

### Backup Strategy

1. **Before migration**: Export ChromaDB collections
   ```bash
   # Export ChromaDB to JSON
   for table in $(ls metaquery_data/); do
     echo "Backing up $table..."
     python -c "import chromadb; c = chromadb.PersistentClient(path='metaquery_data'); col = c.get_collection('ddl_$table'); print(col.get())" > backup_$table.json
   done
   ```

2. **OpenSearch snapshots**: Configure S3 snapshots
   ```bash
   # Register S3 repository
   curl -X PUT \
     -u admin:password \
     https://opensearch-domain/\_snapshot/s3-backups \
     -H "Content-Type: application/json" \
     -d '{
       "type": "s3",
       "settings": {
         "bucket": "my-opensearch-backups",
         "region": "us-east-1"
       }
     }'
   ```

3. **PostgreSQL backups**: Continue existing pgvector backups during Phase 2

---

## Cost Comparison

### Current Costs (Approximate)

| Component | Cost | Notes |
|-----------|------|-------|
| PostgreSQL (t3.medium) | $50-100/month | Including pgvector |
| ChromaDB | $0 | Open source, self-hosted |
| Storage (EBS) | $10-20/month | For pgvector data |
| **Total** | **~$60-120/month** | |

### OpenSearch Costs (Estimated)

| Component | Cost | Notes |
|-----------|------|-------|
| OpenSearch (t3.small.search, 3 nodes) | $50-100/month | HA configuration |
| Storage (EBS) | $10-20/month | Indexed vector data |
| Data transfer | $0-10/month | Minimal cross-region |
| **Total** | **~$60-130/month** | Similar to current |

**Savings**: ~5-10% reduction by decommissioning pgvector (Phase 2)

---

## FAQ & Troubleshooting

### Q: Do I have to do both phases?
**A**: No. Phase 1 (ChromaDB → OpenSearch) is recommended for production. Phase 2 (pgvector → OpenSearch) is optional for simplification.

### Q: How do I handle embedding consistency?
**A**: Both ChromaDB and pgvector default to OpenAI embeddings. Ensure `text-embedding-3-small` is used consistently. OpenSearch uses the same OpenAI API.

### Q: What about data migration for existing customers?
**A**: Use the provided migration scripts. They batch-process documents to avoid overwhelming the API.

### Q: Can I run OpenSearch locally for development?
**A**: Yes! Use Docker:
   ```bash
   docker run -p 9200:9200 \
     -e "discovery.type=single-node" \
     -e "OPENSEARCH_INITIAL_ADMIN_PASSWORD=MyPassword123!" \
     opensearchproject/opensearch:latest
   ```

### Q: How do I monitor OpenSearch performance?
**A**: Use AWS CloudWatch or OpenSearch Dashboards:
   ```bash
   # Enable monitoring
   # Visit: https://domain:9200/_dashboards/
   ```

### Q: What's the maximum vector dimension supported?
**A**: OpenSearch supports up to 16,000 dimensions, but 1536 (OpenAI ada) is recommended.

### Q: Can I migrate back to pgvector if needed?
**A**: Yes. The `migrate_pgvector_to_opensearch.py` script can be reversed by exporting OpenSearch data and re-populating pgvector.

---

## Next Steps

1. **Week 1**: Review this guide with your team
2. **Week 2**: Set up AWS account and OpenSearch domain
3. **Week 3**: Deploy and test Phase 1 migration
4. **Week 4**: Roll out Phase 1 to production
5. **Week 5+**: Plan Phase 2 migration (optional)

For AWS-specific guidance on OpenSearch setup, use Amazon Q: `amazon.q`

---

## Related Documentation

- [AWS OpenSearch Documentation](https://docs.aws.amazon.com/opensearch-service/)
- [OpenSearch Vector Search](https://opensearch.org/docs/latest/search-plugins/vector-search/)
- [ChromaDB Migration Guide](https://docs.trychroma.com/)
- [pgvector Documentation](https://github.com/pgvector/pgvector)

---

**Document Version**: 1.0
**Last Updated**: 2025-10-26
**Status**: Ready for Implementation
