"""
Unit Tests for AgentState (Sprint 1)
Tests state creation, field initialization, and validation.
"""

import pytest
from sql_agent.agents.state import AgentState, create_empty_state


class TestCreateEmptyState:
    """Test create_empty_state helper function."""

    def test_create_state_with_required_fields(self):
        """Test creating state with required fields."""
        state = create_empty_state(
            user_query="What is total revenue?",
            conversation_id=1,
            agent_id=1,
            table_name="sales"
        )

        assert state["user_query"] == "What is total revenue?"
        assert state["conversation_id"] == 1
        assert state["agent_id"] == 1
        assert state["table_name"] == "sales"

    def test_create_state_defaults(self):
        """Test default values in created state."""
        state = create_empty_state(user_query="Test query")

        # Check defaults
        assert state["conversation_id"] == 1
        assert state["agent_id"] == 1
        assert state["table_name"] == ""
        assert state["chat_history"] == []
        assert state["generated_sql"] is None
        assert state["sql_attempt_num"] == 0
        assert state["error"] is None
        assert state["execution_trace"] == []
        assert state["should_retry"] is False

    def test_create_state_without_table_name(self):
        """Test creating state without table_name (uses default empty string)."""
        state = create_empty_state(
            user_query="Query",
            table_name=None
        )

        assert state["table_name"] == ""

    def test_create_state_sql_attempt_starts_at_zero(self):
        """Test sql_attempt_num starts at 0 (not 1)."""
        state = create_empty_state(user_query="Test")
        assert state["sql_attempt_num"] == 0

    def test_state_has_all_required_fields(self):
        """Test that state has all AgentState fields."""
        state = create_empty_state(user_query="Test")

        required_fields = [
            "user_query", "conversation_id", "agent_id", "table_name",
            "chat_history", "system_prompt",
            "generated_sql", "sql_attempt_num", "sql_validation_errors", "query_result",
            "result_summary",
            "needs_chart", "chart_config", "chart_generation_errors", "chart_attempt_num",
            "responses",
            "error", "execution_trace", "should_retry", "retry_reason"
        ]

        for field in required_fields:
            assert field in state, f"Field '{field}' missing from state"

    def test_state_trace_is_mutable_list(self):
        """Test that execution_trace is a mutable list."""
        state = create_empty_state(user_query="Test")
        assert isinstance(state["execution_trace"], list)

        # Should be able to append
        state["execution_trace"].append({"step": "test"})
        assert len(state["execution_trace"]) == 1
        assert state["execution_trace"][0]["step"] == "test"

    def test_state_with_all_parameters(self):
        """Test creating state with all parameters specified."""
        state = create_empty_state(
            user_query="Revenue by region",
            conversation_id=42,
            agent_id=5,
            table_name="sales_data"
        )

        assert state["user_query"] == "Revenue by region"
        assert state["conversation_id"] == 42
        assert state["agent_id"] == 5
        assert state["table_name"] == "sales_data"

    def test_system_prompt_default(self):
        """Test default system prompt."""
        state = create_empty_state(user_query="Test")
        assert "SQL generation assistant" in state["system_prompt"]


class TestAgentStateTyping:
    """Test AgentState type hints and field types."""

    def test_state_numeric_fields_default_to_zero(self):
        """Test numeric fields default to appropriate values."""
        state = create_empty_state(user_query="Test")

        assert state["sql_attempt_num"] == 0
        assert state["chart_attempt_num"] == 0

    def test_state_boolean_fields_default_to_false(self):
        """Test boolean fields default to False."""
        state = create_empty_state(user_query="Test")

        assert state["needs_chart"] is False
        assert state["should_retry"] is False

    def test_state_optional_fields_default_to_none(self):
        """Test optional fields default to None."""
        state = create_empty_state(user_query="Test")

        assert state["generated_sql"] is None
        assert state["sql_validation_errors"] is None
        assert state["query_result"] is None
        assert state["result_summary"] is None
        assert state["chart_config"] is None
        assert state["chart_generation_errors"] is None
        assert state["error"] is None
        assert state["retry_reason"] is None

    def test_state_list_fields_default_to_empty(self):
        """Test list fields default to empty lists."""
        state = create_empty_state(user_query="Test")

        assert state["chat_history"] == []
        assert state["responses"] == []
        assert state["execution_trace"] == []
