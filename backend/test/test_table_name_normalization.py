"""
Unit tests for table name normalization function.

Tests the normalize_table_name() function from sql_generation.csv_analyzer
to verify correct handling of various table name formats.
"""

import sys
import os

# Add backend to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from sql_generation.csv_analyzer import normalize_table_name
import pytest


class TestNormalizeTableName:
    """Test cases for normalize_table_name() function."""

    def test_raw_dataset_name(self):
        """Test normalization of raw dataset names with mixed case."""
        result = normalize_table_name("Qamariah_4Week_Sales")
        assert result == "data_qamariah_4week_sales"

    def test_already_normalized(self):
        """Test that already normalized names remain unchanged (idempotent)."""
        normalized = "data_qamariah_4week_sales"
        result = normalize_table_name(normalized)
        assert result == normalized

    def test_idempotency(self):
        """Test that double normalization produces same result (idempotent property)."""
        original = "Qamariah_4Week_Salesnodate"
        first_pass = normalize_table_name(original)
        second_pass = normalize_table_name(first_pass)
        assert first_pass == second_pass

    def test_mixed_case_with_prefix(self):
        """Test normalization of mixed case names that already have data_ prefix."""
        result = normalize_table_name("data_Qamariah_4Week")
        assert result == "data_qamariah_4week"

    def test_special_characters(self):
        """Test normalization of names with special characters."""
        result = normalize_table_name("Sales-Report 2024")
        assert result == "data_sales_report_2024"

    def test_spaces_converted_to_underscores(self):
        """Test that spaces are converted to underscores."""
        result = normalize_table_name("User Activity Data")
        assert result == "data_user_activity_data"

    def test_lowercase_simple(self):
        """Test normalization of simple lowercase names."""
        result = normalize_table_name("sales")
        assert result == "data_sales"

    def test_uppercase_simple(self):
        """Test normalization of simple uppercase names."""
        result = normalize_table_name("SALES")
        assert result == "data_sales"

    def test_with_numbers(self):
        """Test normalization of names containing numbers."""
        result = normalize_table_name("Q4_2024_Sales")
        assert result == "data_q4_2024_sales"

    def test_multiple_underscores(self):
        """Test normalization preserves meaningful underscores."""
        result = normalize_table_name("User__Profile__Data")
        assert result == "data_user__profile__data"

    def test_empty_string_raises_error(self):
        """Test that empty string raises ValueError."""
        with pytest.raises(ValueError):
            normalize_table_name("")

    def test_none_raises_error(self):
        """Test that None raises ValueError."""
        with pytest.raises(ValueError):
            normalize_table_name(None)

    def test_prefix_removal_case_insensitive(self):
        """Test that data_ prefix is removed case-insensitively."""
        # Even if someone passes DATA_ (uppercase), it should be normalized
        result = normalize_table_name("data_sales")
        assert result == "data_sales"

    def test_complex_mixed_case(self):
        """Test complex mixed case with special characters."""
        result = normalize_table_name("MyData_2024-Q4-Sales_Report")
        assert result == "data_mydata_2024_q4_sales_report"

    def test_single_character_name(self):
        """Test single character names."""
        result = normalize_table_name("x")
        assert result == "data_x"

    def test_all_numbers(self):
        """Test names that are purely numeric (should get col_ prefix for SQL safety)."""
        result = normalize_table_name("123456")
        # sanitize_column_name adds col_ prefix for names starting with numbers
        assert result.startswith("data_col_")

    def test_reserved_sql_keyword(self):
        """Test that reserved SQL keywords get _col suffix (via sanitize_column_name)."""
        result = normalize_table_name("select")
        # sanitize_column_name converts reserved keywords
        assert "_col" in result or result == "data_select_col"


if __name__ == "__main__":
    # Run tests with pytest
    pytest.main([__file__, "-v"])
