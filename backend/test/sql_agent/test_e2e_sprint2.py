"""
Sprint 2: End-to-End Testing
Tests the full pipeline from user query to multi-response output.
"""

import pytest
import sys
import os

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../..'))

from sql_agent.agents.graph import SQLAgent


class TestE2EBasic:
    """Basic E2E flow tests"""

    def test_agent_initialization(self):
        """Agent should initialize without errors"""
        try:
            agent = SQLAgent()
            assert agent is not None
            assert agent.graph is not None
            print("✓ Agent initialized successfully")
        except Exception as e:
            pytest.fail(f"Agent initialization failed: {e}")

    def test_state_creation_and_initialization(self):
        """State should be created with proper defaults"""
        from sql_agent.agents.state import create_empty_state

        state = create_empty_state(
            user_query="Test query",
            conversation_id=1,
            agent_id=1,
            table_name="test_table"
        )

        # Verify state has all required fields
        assert state["user_query"] == "Test query"
        assert state["conversation_id"] == 1
        assert state["agent_id"] == 1
        assert state["table_name"] == "test_table"
        assert state["responses"] == []
        assert state["needs_chart"] is False
        assert state["chart_config"] is None
        assert state["execution_trace"] == []

        print("✓ State creation works correctly")

    def test_graph_flow_with_mock_data(self):
        """Test graph routing with mock data"""
        from sql_agent.agents.state import create_empty_state
        from sql_agent.agents.nodes import determine_chart_needed_node

        # Create state with sample data
        state = create_empty_state("What are sales by region?")
        state["query_result"] = [
            {"region": "North", "sales": 1000},
            {"region": "South", "sales": 1500},
            {"region": "East", "sales": 1200},
        ]

        # Test chart decision
        result = determine_chart_needed_node(state)
        assert result["needs_chart"] is True
        print("✓ Graph routing works for chart-needed data")

        # Test non-chart data
        state2 = create_empty_state("How many records?")
        state2["query_result"] = [{"count": 42}]

        result2 = determine_chart_needed_node(state2)
        assert result2["needs_chart"] is False
        print("✓ Graph routing works for non-chart data")


class TestE2EOutputValidation:
    """Tests for output format validation"""

    def test_multi_response_format_completeness(self):
        """Multi-response format should be complete"""
        from sql_agent.agents.state import create_empty_state
        from sql_agent.agents.nodes import (
            summarization_node,
            output_formatting_node,
        )

        # Create state with responses
        state = create_empty_state("Test query")
        state["responses"] = []
        state["result_summary"] = "5 rows found"
        state["query_result"] = [
            {"id": 1, "name": "Item 1", "value": 100},
            {"id": 2, "name": "Item 2", "value": 200},
        ]

        # Add text response
        result = summarization_node(state)
        assert len(result["responses"]) > 0
        assert any(r["type"] == "text" for r in result["responses"])

        # Format output
        result2 = output_formatting_node(result)

        # Verify complete multi-response format
        response_types = {r["type"] for r in result2["responses"]}
        assert "text" in response_types
        assert "table" in response_types

        print(f"✓ Multi-response format complete: {response_types}")

    def test_response_types_structure(self):
        """Response types should have correct structure"""
        from sql_agent.agents.state import create_empty_state
        from sql_agent.agents.nodes import output_formatting_node

        state = create_empty_state("Test")
        state["responses"] = [
            {"type": "text", "content": "Summary"}
        ]
        state["query_result"] = [{"col": "value"}]
        state["chart_config"] = None

        result = output_formatting_node(state)

        for response in result["responses"]:
            assert "type" in response
            assert response["type"] in ["text", "table", "echart", "error"]

            # Validate structure based on type
            if response["type"] == "text":
                assert "content" in response
            elif response["type"] == "table":
                assert "headers" in response
                assert "rows" in response
            elif response["type"] == "echart":
                assert "option" in response

        print("✓ All response types have correct structure")

    def test_chart_response_data_format(self):
        """Chart responses should have proper ECharts format"""
        from sql_agent.agents.state import create_empty_state
        from sql_agent.agents.nodes import output_formatting_node

        state = create_empty_state("Chart test")
        state["responses"] = [{"type": "text", "content": "Chart data"}]
        state["chart_config"] = {
            "xAxis": {"type": "category", "data": [1, 2, 3]},
            "yAxis": {"type": "value"},
            "series": [{"data": [10, 20, 30], "type": "bar"}]
        }
        state["query_result"] = [
            {"x": 1, "y": 10},
            {"x": 2, "y": 20},
            {"x": 3, "y": 30},
        ]

        result = output_formatting_node(state)

        # Verify chart response exists
        chart_response = None
        for resp in result["responses"]:
            if resp["type"] == "echart":
                chart_response = resp
                break

        assert chart_response is not None
        assert "option" in chart_response
        assert "xAxis" in chart_response["option"]
        assert "series" in chart_response["option"]

        print("✓ Chart response has correct ECharts format")

    def test_table_response_data_format(self):
        """Table responses should have proper format"""
        from sql_agent.agents.state import create_empty_state
        from sql_agent.agents.nodes import output_formatting_node

        state = create_empty_state("Table test")
        state["responses"] = [{"type": "text", "content": "Table data"}]
        state["query_result"] = [
            {"id": 1, "name": "Alice", "score": 95},
            {"id": 2, "name": "Bob", "score": 87},
        ]
        state["chart_config"] = None

        result = output_formatting_node(state)

        # Verify table response exists
        table_response = None
        for resp in result["responses"]:
            if resp["type"] == "table":
                table_response = resp
                break

        assert table_response is not None
        assert "headers" in table_response
        assert "rows" in table_response
        assert len(table_response["headers"]) == 3  # id, name, score
        assert len(table_response["rows"]) == 2
        assert table_response["rows"][0]["id"] == 1

        print("✓ Table response has correct format")


class TestE2EErrorHandling:
    """Tests for error handling in E2E flow"""

    def test_handle_empty_results(self):
        """System should gracefully handle empty results"""
        from sql_agent.agents.state import create_empty_state
        from sql_agent.agents.nodes import (
            determine_chart_needed_node,
            summarization_node,
        )

        state = create_empty_state("No results query")
        state["query_result"] = []

        # Chart should not be needed
        result = determine_chart_needed_node(state)
        assert result["needs_chart"] is False

        # Summary should still work
        result["responses"] = []
        result["result_summary"] = "No data found"
        result2 = summarization_node(result)
        assert len(result2["responses"]) > 0

        print("✓ Empty results handled gracefully")

    def test_handle_large_result_sets(self):
        """System should handle large result sets"""
        from sql_agent.agents.state import create_empty_state
        from sql_agent.agents.nodes import determine_chart_needed_node

        state = create_empty_state("Large dataset query")
        # Create large result set (1001 rows)
        state["query_result"] = [{"id": i, "value": i * 2} for i in range(1001)]

        # Chart should be skipped for large datasets
        result = determine_chart_needed_node(state)
        assert result["needs_chart"] is False
        assert "chart_attempt_num" in result

        print("✓ Large result sets handled correctly (chart skipped)")

    def test_handle_mixed_data_types(self):
        """System should handle mixed data types in results"""
        from sql_agent.agents.state import create_empty_state
        from sql_agent.agents.nodes import determine_chart_needed_node, output_formatting_node

        state = create_empty_state("Mixed data query")
        state["query_result"] = [
            {"id": 1, "name": "Product A", "price": 99.99, "in_stock": True, "date": "2024-01-15"},
            {"id": 2, "name": "Product B", "price": 149.99, "in_stock": False, "date": "2024-01-16"},
        ]

        # Determine chart decision
        result = determine_chart_needed_node(state)
        assert "needs_chart" in result

        # Format output
        result["responses"] = [{"type": "text", "content": "Mixed data"}]
        result2 = output_formatting_node(result)

        # Should have table with all columns
        table_resp = [r for r in result2["responses"] if r["type"] == "table"]
        if table_resp:
            headers = table_resp[0]["headers"]
            assert len(headers) == 5  # id, name, price, in_stock, date

        print("✓ Mixed data types handled correctly")


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
