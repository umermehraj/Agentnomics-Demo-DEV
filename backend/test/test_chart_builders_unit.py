#!/usr/bin/env python3
"""
Unit tests for chart building functions.

Tests _build_simple_chart, _build_grouped_chart, _populate_table_chart, etc.
in isolation without requiring full tile execution flow.
"""
import sys
sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

from sql_agent.agents.nodes import _build_simple_chart, _build_grouped_chart
from sql_agent.tile_generator.tile_builder import EChartsTemplateBuilder

def test_build_simple_chart_bar():
    """Test _build_simple_chart with bar chart"""
    print("\nTest: _build_simple_chart with bar chart")
    data = [
        {"product": "Espresso", "sales": 100},
        {"product": "Latte", "sales": 150},
        {"product": "Cappuccino", "sales": 120}
    ]

    chart = _build_simple_chart(
        data=data,
        chart_type="bar",
        x_col="product",
        y_col="sales",
        title="Product Sales",
        aggregation="none"
    )

    # Verify ECharts structure
    assert "xAxis" in chart, "Missing xAxis"
    assert "yAxis" in chart, "Missing yAxis"
    assert "series" in chart, "Missing series"
    assert chart["xAxis"]["data"] == ["Espresso", "Latte", "Cappuccino"], "X-axis data mismatch"
    assert chart["series"][0]["data"] == [100.0, 150.0, 120.0], "Y-axis data mismatch"
    assert chart["series"][0]["type"] == "bar", "Series type should be bar"
    print("  ✅ PASSED")

def test_populate_table_chart_fixed():
    """Test _populate_table_chart returns proper ECharts format"""
    print("\nTest: _populate_table_chart returns proper ECharts format")
    builder = EChartsTemplateBuilder()

    template = {
        "chart_type": "table",
        "title": "Sales Data",
        "x_axis_column": "item",
        "y_axis_column": "quantity"
    }

    data = [
        {"item": "Coffee", "quantity": 50},
        {"item": "Tea", "quantity": 30},
        {"item": "Juice", "quantity": 20}
    ]

    result = builder._populate_table_chart(template, data)

    # Verify ECharts structure (NOT columns+data)
    assert "option" in result, "Missing 'option' key"
    option = result["option"]

    print(f"  Option keys: {list(option.keys())}")

    # Check for INVALID format
    if "columns" in option and "data" in option:
        print(f"  ❌ STILL USING INVALID FORMAT: has 'columns' and 'data' keys")
        print(f"     Option: {option}")
        raise AssertionError("Still using invalid columns+data format!")

    # Check for VALID format
    assert "xAxis" in option, "Missing xAxis - still using columns+data format!"
    assert "yAxis" in option, "Missing yAxis - still using columns+data format!"
    assert "series" in option, "Missing series - still using columns+data format!"

    # Verify data extraction
    assert option["xAxis"]["data"] == ["Coffee", "Tea", "Juice"], "X-axis data mismatch"
    assert option["series"][0]["data"] == [50.0, 30.0, 20.0], "Y-axis data mismatch"
    print("  ✅ PASSED")

def test_build_grouped_chart():
    """Test _build_grouped_chart with multiple series"""
    print("\nTest: _build_grouped_chart with multiple series")
    data = [
        {"month": "Jan", "product": "Coffee", "sales": 100},
        {"month": "Jan", "product": "Tea", "sales": 50},
        {"month": "Feb", "product": "Coffee", "sales": 120},
        {"month": "Feb", "product": "Tea", "sales": 60}
    ]

    chart = _build_grouped_chart(
        data=data,
        chart_type="line",
        x_col="month",
        y_col="sales",
        group_col="product",
        title="Sales by Product",
        aggregation="none"
    )

    assert "series" in chart, "Missing series"
    assert len(chart["series"]) == 2, f"Expected 2 series, got {len(chart['series'])}"
    print("  ✅ PASSED")

def test_populate_table_chart_no_columns_specified():
    """Test _populate_table_chart when x/y columns not in template"""
    print("\nTest: _populate_table_chart with no columns specified in template")
    builder = EChartsTemplateBuilder()

    template = {
        "chart_type": "table",
        "title": "Data Table"
        # No x_axis_column or y_axis_column
    }

    data = [
        {"name": "Item1", "value": 100},
        {"name": "Item2", "value": 200},
    ]

    result = builder._populate_table_chart(template, data)
    option = result["option"]

    print(f"  Option keys: {list(option.keys())}")

    # Should use first two columns as fallback
    assert "xAxis" in option, "Should fallback to proper ECharts format"
    assert "series" in option, "Missing series"
    print("  ✅ PASSED")

if __name__ == "__main__":
    print("\n" + "="*80)
    print("UNIT TESTS: Chart Building Functions")
    print("="*80)

    try:
        test_build_simple_chart_bar()
        test_populate_table_chart_fixed()
        test_build_grouped_chart()
        test_populate_table_chart_no_columns_specified()

        print("\n" + "="*80)
        print("✅ ALL UNIT TESTS PASSED")
        print("="*80)
    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
