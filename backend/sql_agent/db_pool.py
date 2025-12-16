"""
Database Connection Pool
Manages PostgreSQL connections using psycopg2 connection pooling.
"""

import os
import logging
from typing import Optional
from psycopg2 import pool
from dotenv import load_dotenv

logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Global connection pool
_connection_pool: Optional[pool.SimpleConnectionPool] = None


def initialize_pool(
    host: str = None,
    port: int = None,
    dbname: str = None,
    user: str = None,
    password: str = None,
    minconn: int = 2,
    maxconn: int = 10,
) -> None:
    """
    Initialize the database connection pool.

    Args:
        host: Database host (from env if not provided)
        port: Database port (from env if not provided)
        dbname: Database name (from env if not provided)
        user: Database user (from env if not provided)
        password: Database password (from env if not provided)
        minconn: Minimum connections in pool (default: 2)
        maxconn: Maximum connections in pool (default: 10)
    """
    global _connection_pool

    if _connection_pool is not None:
        logger.warning("Connection pool already initialized")
        return

    # Use provided values or fall back to environment variables
    host = host or os.getenv("DB_HOST", "localhost")
    port = port or int(os.getenv("DB_PORT", 5432))
    dbname = dbname or os.getenv("DB_NAME", "agentnomics")
    user = user or os.getenv("DB_USER", "postgres")
    password = password or os.getenv("DB_PASSWORD", "password")

    try:
        _connection_pool = pool.SimpleConnectionPool(
            minconn,
            maxconn,
            host=host,
            port=port,
            database=dbname,
            user=user,
            password=password,
        )
        logger.info(f"✓ Connection pool initialized: {minconn}-{maxconn} connections")
        logger.info(f"  Host: {host}:{port}, DB: {dbname}")
    except Exception as e:
        logger.error(f"✗ Failed to initialize connection pool: {e}")
        raise


def get_db_connection():
    """
    Get a connection from the pool.

    Returns:
        A database connection from the pool

    Raises:
        RuntimeError: If pool is not initialized
    """
    global _connection_pool

    if _connection_pool is None:
        # Auto-initialize if not already done
        logger.info("Auto-initializing connection pool...")
        initialize_pool()

    try:
        conn = _connection_pool.getconn()
        logger.debug("✓ Got connection from pool")
        return conn
    except Exception as e:
        logger.error(f"✗ Failed to get connection from pool: {e}")
        raise


def return_db_connection(conn):
    """
    Return a connection to the pool.

    Args:
        conn: Database connection to return to pool
    """
    global _connection_pool

    if _connection_pool is None:
        logger.warning("Connection pool not initialized, closing connection directly")
        if conn:
            conn.close()
        return

    try:
        _connection_pool.putconn(conn)
        logger.debug("✓ Returned connection to pool")
    except Exception as e:
        logger.error(f"✗ Failed to return connection to pool: {e}")
        # Try to close it directly if something went wrong
        try:
            if conn:
                conn.close()
        except:
            pass


def close_all_connections() -> None:
    """Close all connections in the pool."""
    global _connection_pool

    if _connection_pool is not None:
        try:
            _connection_pool.closeall()
            logger.info("✓ Closed all connections in pool")
            _connection_pool = None
        except Exception as e:
            logger.error(f"✗ Error closing connection pool: {e}")


def get_pool_status() -> dict:
    """
    Get current pool status.

    Returns:
        Dictionary with pool information
    """
    global _connection_pool

    if _connection_pool is None:
        return {"status": "not_initialized"}

    try:
        return {
            "status": "initialized",
            "closed": _connection_pool.closed,
            "minconn": _connection_pool.minconn,
            "maxconn": _connection_pool.maxconn,
        }
    except Exception as e:
        logger.error(f"✗ Error getting pool status: {e}")
        return {"status": "error", "error": str(e)}
