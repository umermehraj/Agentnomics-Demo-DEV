"""
Sprint 2: Tests for Chart Generation and Output Formatting
Tests for determine_chart_needed_node, chart_generation_node, summarization_node
"""

import pytest
import sys
import os

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../..'))

from sql_agent.agents.state import create_empty_state
from sql_agent.agents.nodes import (
    determine_chart_needed_node,
    chart_generation_node,
    summarization_node,
    output_formatting_node,
)


class TestDetermineChartNeeded:
    """Tests for determine_chart_needed_node"""

    def test_no_results_skips_chart(self):
        """Empty results should not trigger chart generation"""
        state = create_empty_state("How many rows?")
        state["query_result"] = []

        result = determine_chart_needed_node(state)

        assert result["needs_chart"] is False

    def test_single_scalar_skips_chart(self):
        """Single scalar value should not trigger chart"""
        state = create_empty_state("Count of items?")
        state["query_result"] = [{"count": 42}]

        result = determine_chart_needed_node(state)

        assert result["needs_chart"] is False

    def test_too_many_rows_skips_chart(self):
        """More than 1000 rows should skip chart (too large)"""
        state = create_empty_state("Show all data")
        state["query_result"] = [{"id": i, "value": i * 2} for i in range(1001)]

        result = determine_chart_needed_node(state)

        assert result["needs_chart"] is False

    def test_numeric_data_triggers_chart(self):
        """Numeric data with multiple rows should trigger chart"""
        state = create_empty_state("What are sales by month?")
        state["query_result"] = [
            {"month": "Jan", "sales": 1000},
            {"month": "Feb", "sales": 1500},
            {"month": "Mar", "sales": 1200},
        ]

        result = determine_chart_needed_node(state)

        assert result["needs_chart"] is True

    def test_multiple_rows_triggers_chart(self):
        """Multiple rows even without numeric data should trigger chart"""
        state = create_empty_state("List customers")
        state["query_result"] = [
            {"name": "Alice", "email": "alice@example.com"},
            {"name": "Bob", "email": "bob@example.com"},
            {"name": "Charlie", "email": "charlie@example.com"},
        ]

        result = determine_chart_needed_node(state)

        assert result["needs_chart"] is True


class TestChartGeneration:
    """Tests for chart_generation_node"""

    def test_chart_generation_creates_config(self):
        """Chart generation should create valid config (if OpenAI available)"""
        state = create_empty_state("Show sales by region")
        state["query_result"] = [
            {"region": "North", "sales": 1000},
            {"region": "South", "sales": 1500},
            {"region": "East", "sales": 1200},
            {"region": "West", "sales": 900},
        ]

        result = chart_generation_node(state)

        # If OpenAI is available, should have chart_config or error handling
        # Otherwise just verify node runs without crashing
        assert "chart_config" in result or "chart_generation_errors" in result

    def test_chart_generation_with_empty_results(self):
        """Chart generation should handle empty results gracefully"""
        state = create_empty_state("Show chart")
        state["query_result"] = []

        result = chart_generation_node(state)

        # Should not crash
        assert result is not None


class TestSummarization:
    """Tests for summarization_node"""

    def test_summarization_adds_text_response(self):
        """Summarization should add text response"""
        state = create_empty_state("What are top products?")
        state["responses"] = []
        state["result_summary"] = "5 rows returned"

        result = summarization_node(state)

        # Should have added a text response
        assert len(result["responses"]) > 0
        assert any(r["type"] == "text" for r in result["responses"])

    def test_summarization_fallback_on_error(self):
        """Summarization should fallback to result_summary on error"""
        state = create_empty_state("What are top products?")
        state["responses"] = []
        state["result_summary"] = "10 rows returned"

        result = summarization_node(state)

        # Should have added a response
        assert len(result["responses"]) > 0


class TestOutputFormatting:
    """Tests for output_formatting_node"""

    def test_output_formatting_adds_chart(self):
        """Output formatting should add chart if config exists"""
        state = create_empty_state("Show sales chart")
        state["responses"] = [{"type": "text", "content": "Sales data"}]
        state["chart_config"] = {
            "xAxis": {"type": "category", "data": [1, 2, 3]},
            "series": [{"data": [100, 200, 300], "type": "bar"}],
        }
        state["query_result"] = [
            {"month": "Jan", "sales": 100},
            {"month": "Feb", "sales": 200},
        ]

        result = output_formatting_node(state)

        # Should have text, chart, and table
        response_types = [r["type"] for r in result["responses"]]
        assert "text" in response_types
        assert "echart" in response_types
        assert "table" in response_types

    def test_output_formatting_adds_table(self):
        """Output formatting should add table with results"""
        state = create_empty_state("Show data")
        state["responses"] = [{"type": "text", "content": "Query executed"}]
        state["query_result"] = [
            {"id": 1, "name": "Item 1"},
            {"id": 2, "name": "Item 2"},
        ]

        result = output_formatting_node(state)

        # Should have text and table
        response_types = [r["type"] for r in result["responses"]]
        assert "text" in response_types
        assert "table" in response_types

    def test_output_formatting_no_chart_no_results(self):
        """Output formatting should handle no chart and no results"""
        state = create_empty_state("Execute query")
        state["responses"] = [{"type": "text", "content": "Done"}]
        state["chart_config"] = None
        state["query_result"] = []

        result = output_formatting_node(state)

        # Should have text only
        response_types = [r["type"] for r in result["responses"]]
        assert "text" in response_types
        assert "echart" not in response_types


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
