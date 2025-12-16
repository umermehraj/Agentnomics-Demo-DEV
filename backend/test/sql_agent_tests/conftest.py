"""
Pytest Configuration and Fixtures for LanGraph Tests
"""

import pytest
import logging
from unittest.mock import Mock, MagicMock, patch
import sys
import os

# Add parent directories to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../..'))

from sql_agent.agents.state import AgentState, create_empty_state
from sql_agent.agents.validators import SQLValidator

# Configure logging for tests
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@pytest.fixture
def sample_state():
    """Create a sample AgentState for testing."""
    return create_empty_state(
        user_query="What is the total revenue by region?",
        conversation_id=1,
        agent_id=1,
        table_name="sales"
    )


@pytest.fixture
def mock_db_connection():
    """Create a mock database connection."""
    conn = Mock()
    cursor = Mock()

    # Mock cursor description (column names)
    cursor.description = [("region", "text"), ("revenue", "numeric")]

    # Mock fetchall to return sample data
    cursor.fetchall.return_value = [
        ("North", 100000.50),
        ("South", 85000.75),
        ("East", 92000.25),
        ("West", 78000.00),
    ]

    conn.cursor.return_value = cursor
    conn.commit = Mock()

    return conn


@pytest.fixture
def mock_metaquery_manager():
    """Create a mock MetaQueryManager."""
    with patch('langgraph.agents.nodes.MetaQueryManager') as mock:
        mock.generate_sql.return_value = "SELECT region, SUM(revenue) as total_revenue FROM sales GROUP BY region"
        mock.get_for_table.return_value = Mock()
        yield mock


@pytest.fixture
def mock_openai_client():
    """Create a mock OpenAI client."""
    with patch('langgraph.metaquery.llm.openai_chat.OpenAI') as mock:
        client_instance = Mock()
        response = Mock()
        response.choices = [Mock(message=Mock(content="SELECT * FROM sales LIMIT 10"))]
        client_instance.chat.completions.create.return_value = response
        mock.return_value = client_instance
        yield mock


@pytest.fixture
def mock_db_pool():
    """Create a mock database connection pool."""
    with patch('langgraph.agents.nodes.get_db_connection') as mock_get:
        with patch('langgraph.agents.nodes.return_db_connection') as mock_return:
            mock_get.return_value = Mock()  # Return mock connection
            yield (mock_get, mock_return)


@pytest.fixture
def sql_validator():
    """SQLValidator instance for testing."""
    return SQLValidator()


@pytest.fixture
def valid_select_queries():
    """Collection of valid SELECT queries."""
    return [
        "SELECT * FROM sales",
        "SELECT id, name, revenue FROM customers WHERE revenue > 1000",
        "SELECT region, SUM(revenue) FROM sales GROUP BY region",
        "SELECT * FROM sales WHERE created_at > '2024-01-01' ORDER BY revenue DESC LIMIT 10",
        "SELECT a.id, b.name FROM table_a a JOIN table_b b ON a.id = b.a_id",
    ]


@pytest.fixture
def invalid_queries():
    """Collection of invalid queries (should fail validation)."""
    return [
        ("DELETE FROM sales", "DELETE keyword"),
        ("UPDATE sales SET revenue = 0", "UPDATE keyword"),
        ("INSERT INTO sales VALUES (1, 'test')", "INSERT keyword"),
        ("DROP TABLE sales", "DROP keyword"),
        ("SELECT * FROM sales);", "Extra semicolon"),
        ("SELECT * FROM sales WHERE (unclosed", "Unmatched parenthesis"),
        ("DROP TABLE sales; -- comment", "DROP keyword with comment"),
    ]


@pytest.fixture
def mock_chromadb():
    """Create a mock ChromaDB client."""
    with patch('langgraph.metaquery.vectorstore.chroma_store.chromadb.PersistentClient') as mock:
        chroma_client = Mock()
        collection = Mock()

        # Mock query to return DDL
        collection.query.return_value = {
            "documents": [[
                "CREATE TABLE sales (id INT, region TEXT, revenue NUMERIC)",
                "CREATE TABLE customers (id INT, name TEXT)"
            ]]
        }

        chroma_client.get_or_create_collection.return_value = collection
        mock.return_value = chroma_client
        yield mock


class MockCursor:
    """Mock database cursor for testing."""

    def __init__(self, description=None, fetchall_data=None):
        self.description = description or [("id", "integer"), ("name", "text")]
        self.fetchall_data = fetchall_data or [(1, "Test"), (2, "Data")]
        self._executed = False
        self._query = None

    def execute(self, query, params=None):
        self._executed = True
        self._query = query

        # Validate SELECT-only
        if not query.strip().upper().startswith("SELECT"):
            raise Exception("Only SELECT queries allowed")

    def fetchall(self):
        if not self._executed:
            raise Exception("Query not executed")
        return self.fetchall_data

    def close(self):
        pass


class MockConnection:
    """Mock database connection for testing."""

    def __init__(self, description=None, data=None):
        self.cursor_obj = MockCursor(description, data)

    def cursor(self):
        return self.cursor_obj

    def commit(self):
        pass

    def close(self):
        pass


@pytest.fixture
def mock_connection():
    """Create a MockConnection instance."""
    return MockConnection()
