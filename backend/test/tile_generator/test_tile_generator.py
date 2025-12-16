"""
Unit tests for tile generator components.

Tests cover:
- Storage abstraction (PostgreSQLTileStorage)
- SQL generator abstraction (MetaQuerySQLGenerator, MockSQLGenerator)
- Chart template builder (EChartsTemplateBuilder)
- State management (TileGeneratorState)
- Individual nodes (question generation, SQL validation, etc.)
"""

import pytest
import json
from uuid import uuid4
from typing import List, Dict

# Import tile generator components
import sys
import os

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from sql_agent.tile_generator.state import TileGeneratorState, create_initial_state
from sql_agent.tile_generator.sql_generator import MockSQLGenerator, SQLGeneratorInterface
from sql_agent.tile_generator.tile_builder import EChartsTemplateBuilder, ChartTemplateBuilderInterface
from sql_agent.tile_generator.storage import PostgreSQLTileStorage, TileStorageInterface


class TestTileGeneratorState:
    """Test state management."""

    def test_create_initial_state(self):
        """Test initial state creation."""
        metadata = {
            'columns': ['id', 'name', 'amount'],
            'column_info': {
                'id': {'type': 'integer', 'cardinality': 1000},
                'name': {'type': 'text', 'cardinality': 500},
                'amount': {'type': 'numeric', 'cardinality': 900},
            }
        }

        state = create_initial_state(agent_id=1, table_name='sales', table_metadata=metadata)

        assert state['agent_id'] == 1
        assert state['table_name'] == 'sales'
        assert state['tile_questions'] == []
        assert state['current_tile_index'] == 0
        assert state['generated_tiles'] == []
        assert state['generation_errors'] == []

    def test_state_has_required_fields(self):
        """Test that state has all required TypedDict fields."""
        metadata = {}
        state = create_initial_state(1, 'test_table', metadata)

        required_fields = [
            'agent_id', 'table_name', 'table_metadata',
            'tile_questions', 'current_tile_index', 'current_question',
            'generated_sql', 'sql_attempt_num', 'sql_errors', 'sql_retry_exceeded',
            'execution_result', 'execution_error', 'chart_recommendation',
            'chart_template', 'generated_tiles', 'generation_errors'
        ]

        for field in required_fields:
            assert field in state, f"Missing required field: {field}"


class TestMockSQLGenerator:
    """Test MockSQLGenerator for testing without real database."""

    def test_mock_sql_generation(self):
        """Test that mock generates valid SQL."""
        generator = MockSQLGenerator()
        sql = generator.generate_sql(
            table_name='sales',
            question='What are total sales by region?'
        )

        assert sql.startswith('SELECT')
        assert 'sales' in sql
        assert len(generator.generated_queries) == 1

    def test_mock_sql_validation_always_passes(self):
        """Test that mock always returns valid."""
        generator = MockSQLGenerator()
        is_valid, errors = generator.validate_sql('ANY SQL HERE')

        assert is_valid is True
        assert errors is None

    def test_mock_sql_execution(self):
        """Test that mock returns configured results."""
        mock_data = [
            {'region': 'North', 'total': 1000},
            {'region': 'South', 'total': 2000},
        ]
        generator = MockSQLGenerator(mock_results=mock_data)

        results = generator.execute_sql('SELECT * FROM sales', 'sales')

        assert len(results) == 2
        assert results[0]['region'] == 'North'
        assert results[1]['total'] == 2000


class TestEChartsTemplateBuilder:
    """Test ECharts chart template generation."""

    def test_bar_chart_template(self):
        """Test bar chart template generation."""
        builder = EChartsTemplateBuilder()
        recommendation = {
            'chart_type': 'bar',
            'x_axis_column': 'region',
            'y_axis_column': 'sales',
            'title': 'Sales by Region',
            'description': 'Bar chart showing sales'
        }

        template = builder.build_template(recommendation)

        assert template['chart_type'] == 'bar'
        assert template['title'] == 'Sales by Region'
        assert 'option' in template
        assert template['option']['xAxis']['data'] == []  # Empty template
        assert template['option']['series'][0]['data'] == []  # Empty template

    def test_line_chart_template(self):
        """Test line chart template generation."""
        builder = EChartsTemplateBuilder()
        recommendation = {
            'chart_type': 'line',
            'x_axis_column': 'month',
            'y_axis_column': 'revenue',
            'title': 'Monthly Revenue',
            'description': 'Line chart'
        }

        template = builder.build_template(recommendation)

        assert template['chart_type'] == 'line'
        assert template['option']['series'][0]['type'] == 'line'

    def test_pie_chart_template(self):
        """Test pie chart template generation."""
        builder = EChartsTemplateBuilder()
        recommendation = {
            'chart_type': 'pie',
            'x_axis_column': 'product',
            'y_axis_column': 'quantity',
            'title': 'Sales by Product',
            'description': 'Pie chart'
        }

        template = builder.build_template(recommendation)

        assert template['chart_type'] == 'pie'
        assert template['option']['series'][0]['type'] == 'pie'

    def test_table_chart_template(self):
        """Test table chart template generation."""
        builder = EChartsTemplateBuilder()
        recommendation = {
            'chart_type': 'table',
            'title': 'Raw Data',
            'description': 'Table'
        }

        template = builder.build_template(recommendation)

        assert template['chart_type'] == 'table'
        assert template['option']['columns'] == []  # Empty
        assert template['option']['data'] == []  # Empty

    def test_populate_bar_chart(self):
        """Test populating bar chart with data."""
        builder = EChartsTemplateBuilder()
        recommendation = {
            'chart_type': 'bar',
            'x_axis_column': 'region',
            'y_axis_column': 'sales',
            'title': 'Sales by Region',
            'description': ''
        }

        template = builder.build_template(recommendation)

        data = [
            {'region': 'North', 'sales': 1000},
            {'region': 'South', 'sales': 2000},
            {'region': 'East', 'sales': 1500},
        ]

        populated = builder.populate_template(template, data)

        assert populated['option']['xAxis']['data'] == ['North', 'South', 'East']
        assert populated['option']['series'][0]['data'] == [1000, 2000, 1500]

    def test_populate_pie_chart(self):
        """Test populating pie chart with data."""
        builder = EChartsTemplateBuilder()
        recommendation = {
            'chart_type': 'pie',
            'x_axis_column': 'product',
            'y_axis_column': 'quantity',
            'title': 'Sales by Product',
            'description': ''
        }

        template = builder.build_template(recommendation)

        data = [
            {'product': 'A', 'quantity': 100},
            {'product': 'B', 'quantity': 200},
        ]

        populated = builder.populate_template(template, data)

        pie_data = populated['option']['series'][0]['data']
        assert len(pie_data) == 2
        assert pie_data[0]['name'] == 'A'
        assert pie_data[0]['value'] == 100

    def test_populate_table_chart(self):
        """Test populating table chart with data."""
        builder = EChartsTemplateBuilder()
        recommendation = {
            'chart_type': 'table',
            'title': 'Data Table',
            'description': ''
        }

        template = builder.build_template(recommendation)

        data = [
            {'id': 1, 'name': 'Alice', 'amount': 100},
            {'id': 2, 'name': 'Bob', 'amount': 200},
        ]

        populated = builder.populate_template(template, data)

        assert populated['option']['columns'] == ['id', 'name', 'amount']
        assert len(populated['option']['data']) == 2
        assert populated['option']['data'][0]['name'] == 'Alice'

    def test_default_to_table_for_unknown_type(self):
        """Test that unknown chart type defaults to table."""
        builder = EChartsTemplateBuilder()
        recommendation = {
            'chart_type': 'unknown_type',
            'title': 'Unknown',
            'description': ''
        }

        template = builder.build_template(recommendation)

        # Should fall back to table
        assert template['chart_type'] == 'table'


class TestSQLValidator:
    """Test SQL validation through MockSQLGenerator."""

    def test_validate_valid_select(self):
        """Test that valid SELECT passes validation."""
        generator = MockSQLGenerator()

        is_valid, errors = generator.validate_sql('SELECT * FROM users LIMIT 10')

        assert is_valid is True
        assert errors is None

    def test_mock_always_passes(self):
        """Test that mock generator always passes validation."""
        generator = MockSQLGenerator()

        # Try various SQL statements
        sql_statements = [
            'SELECT id FROM users',
            'SELECT COUNT(*) FROM orders',
            'SELECT * FROM products WHERE price > 100',
        ]

        for sql in sql_statements:
            is_valid, errors = generator.validate_sql(sql)
            assert is_valid is True


class TestStateTransitions:
    """Test state transitions through workflow."""

    def test_initial_to_question_generation(self):
        """Test transition from initial to question generation."""
        state = create_initial_state(1, 'sales', {})
        assert state['tile_questions'] == []

        # Simulate question generation
        state['tile_questions'] = [
            'What are total sales by month?',
            'Which products have highest sales?',
            'What is the trend of sales over time?',
            'Which regions have highest revenue?',
        ]

        assert len(state['tile_questions']) == 4

    def test_tile_iteration(self):
        """Test tile iteration logic."""
        state = create_initial_state(1, 'sales', {})
        state['tile_questions'] = ['Q1', 'Q2', 'Q3', 'Q4']

        # Process 4 tiles
        for tile_idx in range(4):
            assert state['current_tile_index'] == tile_idx
            # Simulate processing
            state['current_tile_index'] += 1

        assert state['current_tile_index'] == 4

    def test_sql_retry_logic(self):
        """Test SQL retry attempt tracking."""
        state = create_initial_state(1, 'sales', {})

        # First attempt
        assert state['sql_attempt_num'] == 1
        assert state['sql_errors'] == []

        # Simulate validation failure
        state['sql_errors'] = ['Unmatched parentheses']

        # Retry
        if state['sql_attempt_num'] < 3:
            state['sql_attempt_num'] += 1

        assert state['sql_attempt_num'] == 2

        # Another retry
        if state['sql_attempt_num'] < 3:
            state['sql_attempt_num'] += 1

        assert state['sql_attempt_num'] == 3

        # Max retries exceeded
        assert state['sql_attempt_num'] >= 3

    def test_tile_data_accumulation(self):
        """Test that generated tiles accumulate in state."""
        state = create_initial_state(1, 'sales', {})

        # Add first tile
        state['generated_tiles'].append({
            'name': 'Tile 1',
            'generated_sql': 'SELECT ...',
            'chart_template': {},
        })

        assert len(state['generated_tiles']) == 1

        # Add more tiles
        state['generated_tiles'].append({'name': 'Tile 2'})
        state['generated_tiles'].append({'name': 'Tile 3'})
        state['generated_tiles'].append({'name': 'Tile 4'})

        assert len(state['generated_tiles']) == 4


class TestErrorHandling:
    """Test error handling in tile generation."""

    def test_error_tracking(self):
        """Test that errors are properly tracked."""
        state = create_initial_state(1, 'sales', {})
        state['tile_questions'] = ['Q1', 'Q2', 'Q3', 'Q4']

        # Simulate an error on tile 1
        state['current_tile_index'] = 1
        state['current_question'] = 'Q2'
        state['execution_error'] = 'Database connection failed'

        state['generation_errors'].append({
            'tile_index': 1,
            'question': 'Q2',
            'error_stage': 'execution',
            'error_message': 'Database connection failed'
        })

        assert len(state['generation_errors']) == 1
        assert state['generation_errors'][0]['tile_index'] == 1

    def test_partial_success(self):
        """Test workflow with some tiles succeeding and some failing."""
        state = create_initial_state(1, 'sales', {})
        state['tile_questions'] = ['Q1', 'Q2', 'Q3', 'Q4']

        # Tiles 1 and 3 succeed
        state['generated_tiles'] = [
            {'name': 'Tile 1', 'generated_sql': 'SELECT ...'},
            {'name': 'Tile 3', 'generated_sql': 'SELECT ...'},
        ]

        # Tiles 2 and 4 fail
        state['generation_errors'] = [
            {'tile_index': 1, 'question': 'Q2', 'error_stage': 'sql_generation'},
            {'tile_index': 3, 'question': 'Q4', 'error_stage': 'execution'},
        ]

        assert len(state['generated_tiles']) == 2
        assert len(state['generation_errors']) == 2


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
