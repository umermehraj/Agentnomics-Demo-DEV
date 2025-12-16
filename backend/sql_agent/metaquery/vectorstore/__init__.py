"""Vector Store Module - SQL Vector Store using pgvector backend"""

# Import from new sql_store module (new name)
from sql_agent.metaquery.vectorstore.sql_store import SQLVectorStore

# Backward compatibility alias
ChromaVectorStore = SQLVectorStore

__all__ = ["SQLVectorStore", "ChromaVectorStore"]
