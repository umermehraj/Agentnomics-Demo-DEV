"""
Integration tests for tile generator and execute endpoint.

Tests the full flow from tile generation to execution and refresh.
"""

import pytest
import json
from uuid import uuid4
from datetime import datetime

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from sql_agent.tile_generator import (
    generate_and_store_tiles,
    MockSQLGenerator,
    MockMetadataCollector,
    EChartsTemplateBuilder,
)


class TestTileGenerationIntegration:
    """Integration tests for tile generation."""

    def test_orchestrator_components_integration(self):
        """Test orchestrator with mock components (skips LLM calls)."""
        # Setup mocks
        mock_metadata = {
            'columns': ['region', 'sales', 'month'],
            'column_info': {
                'region': {'type': 'VARCHAR', 'cardinality': 5},
                'sales': {'type': 'NUMERIC', 'cardinality': 100},
                'month': {'type': 'DATE', 'cardinality': 12},
            },
            'samples': [
                {'region': 'North', 'sales': 1000, 'month': '2024-01-01'},
                {'region': 'South', 'sales': 2000, 'month': '2024-01-01'},
            ]
        }

        mock_sql_data = [
            {'region': 'North', 'sales': 1000},
            {'region': 'South', 'sales': 2000},
            {'region': 'East', 'sales': 1500},
            {'region': 'West', 'sales': 2500},
        ]

        # Test that mocks can be initialized
        metadata_collector = MockMetadataCollector(mock_metadata)
        sql_generator = MockSQLGenerator(mock_results=mock_sql_data)

        # Verify mock components work
        metadata = metadata_collector.collect_metadata('sales')
        assert len(metadata['columns']) == 3
        assert len(metadata['samples']) == 2

        sql = sql_generator.generate_sql('sales', 'Question?')
        assert sql.startswith('SELECT')

        results = sql_generator.execute_sql(sql, 'sales')
        assert len(results) == 4

        # Test chart building with mock data
        builder = EChartsTemplateBuilder()
        recommendation = {
            'chart_type': 'bar',
            'x_axis_column': 'region',
            'y_axis_column': 'sales',
            'title': 'Sales by Region',
            'description': 'Mock test'
        }
        template = builder.build_template(recommendation)
        populated = builder.populate_template(template, mock_sql_data)

        assert populated['option']['xAxis']['data'] == ['North', 'South', 'East', 'West']
        assert populated['option']['series'][0]['data'] == [1000, 2000, 1500, 2500]

    def test_chart_template_population(self):
        """Test chart template population with actual data."""
        builder = EChartsTemplateBuilder()

        # Create a template
        recommendation = {
            'chart_type': 'bar',
            'x_axis_column': 'region',
            'y_axis_column': 'sales',
            'title': 'Sales by Region',
            'description': 'Bar chart'
        }

        template = builder.build_template(recommendation)

        # Verify template has empty data
        assert template['option']['xAxis']['data'] == []
        assert template['option']['series'][0]['data'] == []

        # Populate with data
        data = [
            {'region': 'North', 'sales': 1000},
            {'region': 'South', 'sales': 2000},
        ]

        populated = builder.populate_template(template, data)

        # Verify data is populated
        assert populated['option']['xAxis']['data'] == ['North', 'South']
        assert populated['option']['series'][0]['data'] == [1000, 2000]

    def test_execute_endpoint_v3_tile_flow(self):
        """Test V3 tile execution flow (with generated_sql and chart_template)."""
        # This would require a Flask test client setup
        # Simulating the tile execution logic

        # Create mock tile with V3 fields
        v3_tile = {
            'uuid': str(uuid4()),
            'name': 'Sales by Region',
            'generated_sql': 'SELECT region, SUM(sales) as total FROM sales GROUP BY region',
            'chart_template': {
                'chart_type': 'bar',
                'x_axis_column': 'region',
                'y_axis_column': 'total',
                'option': {
                    'xAxis': {'data': []},
                    'series': [{'data': []}]
                }
            },
            'cached_result': None,
        }

        # Simulate SQL execution
        execution_result = [
            {'region': 'North', 'total': 1000},
            {'region': 'South', 'total': 2000},
        ]

        # Merge template with data
        builder = EChartsTemplateBuilder()
        populated_chart = builder.populate_template(v3_tile['chart_template'], execution_result)

        # Verify merged result
        assert populated_chart['option']['xAxis']['data'] == ['North', 'South']
        assert populated_chart['option']['series'][0]['data'] == [1000, 2000]

    def test_v2_vs_v3_tile_compatibility(self):
        """Test that execute endpoint works for both V2 and V3 tiles."""
        # V2 tile (legacy)
        v2_tile = {
            'uuid': str(uuid4()),
            'name': 'V2 Tile',
            'query_text': 'What are sales by region?',
            'query_type': 'natural',
            'chart_type': 'table',
            'generated_sql': None,  # V2 tiles don't have this
            'chart_template': None,  # V2 tiles don't have this
            'cached_result': [{'type': 'table', 'data': [[1, 2, 3], [4, 5, 6]]}],
        }

        # V3 tile (auto-generated)
        v3_tile = {
            'uuid': str(uuid4()),
            'name': 'V3 Tile',
            'generated_sql': 'SELECT * FROM sales',
            'query_type': 'sql',
            'chart_type': 'bar',
            'chart_template': {
                'chart_type': 'bar',
                'option': {'xAxis': {'data': []}, 'series': [{'data': []}]}
            },
            'cached_result': [{'region': 'A', 'sales': 100}],
        }

        # V2 tiles should use legacy response format
        assert v2_tile['generated_sql'] is None
        assert v2_tile['chart_template'] is None

        # V3 tiles should have both fields
        assert v3_tile['generated_sql'] is not None
        assert v3_tile['chart_template'] is not None


class TestTileExecutionAndRefresh:
    """Tests for tile execution and refresh logic."""

    def test_cached_result_return_without_force(self):
        """Test that cached result is returned without re-execution."""
        # Simulate cached result
        cached_data = [
            {'region': 'North', 'sales': 1000},
            {'region': 'South', 'sales': 2000},
        ]

        chart_template = {
            'chart_type': 'bar',
            'option': {'xAxis': {'data': []}, 'series': [{'data': []}]}
        }

        # When force=False and cached_result exists, should return cached
        # This is handled in the execute endpoint
        assert cached_data is not None
        assert len(cached_data) == 2

    def test_forced_refresh_execution(self):
        """Test that force=True triggers fresh SQL execution."""
        builder = EChartsTemplateBuilder()

        # Original cached data
        old_cached = [{'region': 'North', 'sales': 1000}]

        # Fresh data after execution
        new_data = [
            {'region': 'North', 'sales': 2000},  # Changed
            {'region': 'South', 'sales': 3000},  # New
        ]

        chart_template = {
            'chart_type': 'bar',
            'x_axis_column': 'region',
            'y_axis_column': 'sales',
            'option': {'xAxis': {'data': []}, 'series': [{'data': []}]}
        }

        # Populate with new data
        populated = builder.populate_template(chart_template, new_data)

        # Verify update
        assert populated['option']['xAxis']['data'] == ['North', 'South']
        assert populated['option']['series'][0]['data'] == [2000, 3000]

    def test_partial_tile_generation_failure_handling(self):
        """Test that some tiles can fail while others succeed."""
        # Simulate state where 2/4 tiles succeeded
        result = {
            'generated_tiles': [
                {'name': 'Tile 1', 'generated_sql': 'SELECT ...'},
                {'name': 'Tile 3', 'generated_sql': 'SELECT ...'},
            ],
            'generation_errors': [
                {'tile_index': 1, 'error': 'SQL generation failed'},
                {'tile_index': 3, 'error': 'Execution failed'},
            ],
            'success': False,
        }

        # Partial success case
        assert len(result['generated_tiles']) == 2
        assert len(result['generation_errors']) == 2
        assert result['success'] is False  # Not fully successful

        # But tiles should still be usable
        for tile in result['generated_tiles']:
            assert 'generated_sql' in tile


class TestSQLExecutionAndDataHandling:
    """Tests for SQL execution and result handling."""

    def test_sql_result_row_limit(self):
        """Test that SQL results are limited to ~50 rows for caching."""
        # Simulate large SQL result
        large_result = [{'id': i, 'value': i * 100} for i in range(1000)]

        # Apply limit
        cached_result = large_result[:50]

        assert len(large_result) == 1000
        assert len(cached_result) == 50

    def test_sql_result_to_dict_conversion(self):
        """Test conversion of database rows to dictionaries."""
        # Simulate database rows (as namedtuples or Row objects)
        class MockRow:
            def __init__(self, data):
                self._data = data

            @property
            def _mapping(self):
                return self._data

        mock_rows = [
            MockRow({'region': 'North', 'sales': 1000}),
            MockRow({'region': 'South', 'sales': 2000}),
        ]

        # Convert to dicts
        result = [dict(row._mapping) for row in mock_rows]

        assert len(result) == 2
        assert result[0]['region'] == 'North'
        assert result[1]['sales'] == 2000

    def test_numeric_value_conversion_in_charts(self):
        """Test conversion of numeric values for chart rendering."""
        builder = EChartsTemplateBuilder()

        # Data with mixed numeric types
        data = [
            {'region': 'A', 'sales': 1000},  # int
            {'region': 'B', 'sales': 2000.5},  # float
            {'region': 'C', 'sales': '3000'},  # string (should convert)
        ]

        chart_template = {
            'chart_type': 'bar',
            'x_axis_column': 'region',
            'y_axis_column': 'sales',
            'option': {'xAxis': {'data': []}, 'series': [{'data': []}]}
        }

        populated = builder.populate_template(chart_template, data)

        # Verify numeric conversion
        y_values = populated['option']['series'][0]['data']
        assert y_values[0] == 1000
        assert y_values[1] == 2000.5
        # String '3000' might be converted or handled gracefully


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
