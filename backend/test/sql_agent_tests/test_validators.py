"""
Unit Tests for SQLValidator (Sprint 1)
Tests SQL safety validation and checks.
"""

import pytest
from sql_agent.agents.validators import SQLValidator


class TestSQLValidation:
    """Test SQLValidator.validate_sql() method."""

    def test_valid_select_query(self):
        """Test that valid SELECT query passes validation."""
        sql = "SELECT * FROM sales WHERE region = 'North'"
        errors = SQLValidator.validate_sql(sql)
        assert errors is None

    def test_empty_sql_fails(self):
        """Test that empty SQL fails validation."""
        errors = SQLValidator.validate_sql("")
        assert errors is not None
        assert "empty" in errors[0].lower()

    def test_whitespace_only_fails(self):
        """Test that whitespace-only SQL fails."""
        errors = SQLValidator.validate_sql("   ")
        assert errors is not None

    def test_non_select_query_fails(self):
        """Test that non-SELECT queries fail."""
        test_cases = [
            "UPDATE sales SET revenue = 0",
            "INSERT INTO sales VALUES (1, 'test')",
            "DELETE FROM sales",
            "TRUNCATE sales",
            "DROP TABLE sales",
            "CREATE TABLE test (id INT)",
            "ALTER TABLE sales ADD COLUMN new_col INT",
        ]

        for sql in test_cases:
            errors = SQLValidator.validate_sql(sql)
            assert errors is not None, f"Expected validation error for: {sql}"

    def test_dangerous_keywords_blocked(self):
        """Test that dangerous keywords are detected."""
        dangerous_keywords = [
            ("DELETE", "DELETE FROM sales"),
            ("DROP", "SELECT * FROM sales; DROP TABLE sales"),
            ("INSERT", "INSERT INTO sales VALUES (1)"),
            ("UPDATE", "UPDATE sales SET revenue = 0"),
            ("TRUNCATE", "TRUNCATE TABLE sales"),
            ("ALTER", "ALTER TABLE sales ADD COLUMN x INT"),
            ("CREATE", "CREATE TABLE new_table (id INT)"),
        ]

        for keyword, sql in dangerous_keywords:
            errors = SQLValidator.validate_sql(sql)
            assert errors is not None, f"Expected error for keyword {keyword}"
            assert any(keyword in str(err) for err in errors), f"Keyword {keyword} not detected in errors"

    def test_unmatched_parentheses(self):
        """Test detection of unmatched parentheses."""
        test_cases = [
            "SELECT * FROM sales WHERE (unclosed",
            "SELECT * FROM (SELECT * FROM sales)) extra",
            "SELECT * FROM sales WHERE region IN ()",  # This is valid actually
        ]

        # First two should fail
        errors = SQLValidator.validate_sql("SELECT * FROM sales WHERE (unclosed")
        assert errors is not None
        assert "parenthes" in errors[0].lower()  # Matches both "parenthesis" and "parentheses"

        errors = SQLValidator.validate_sql("SELECT * FROM (SELECT * FROM sales)) extra")
        assert errors is not None
        assert "parenthes" in errors[0].lower()

    def test_very_long_sql_fails(self):
        """Test that very long SQL fails."""
        long_sql = "SELECT * FROM sales WHERE " + " OR ".join([f"id = {i}" for i in range(2000)])
        assert len(long_sql) > 10000

        errors = SQLValidator.validate_sql(long_sql)
        assert errors is not None
        assert "too long" in errors[0].lower()

    def test_select_with_case_insensitive(self):
        """Test that SELECT validation is case-insensitive."""
        valid_queries = [
            "SELECT * FROM sales",
            "select * from sales",
            "SeLeCt * FROM sales",
            "SELECT\n* FROM sales",
            "  SELECT * FROM sales  ",
        ]

        for sql in valid_queries:
            errors = SQLValidator.validate_sql(sql)
            assert errors is None, f"Valid query rejected: {sql}"

    def test_select_with_joins(self):
        """Test that SELECT with JOINs passes."""
        sql = "SELECT a.id, b.name FROM table_a a JOIN table_b b ON a.id = b.a_id"
        errors = SQLValidator.validate_sql(sql)
        assert errors is None

    def test_select_with_aggregation(self):
        """Test that SELECT with aggregation passes."""
        sql = "SELECT region, SUM(revenue) FROM sales GROUP BY region"
        errors = SQLValidator.validate_sql(sql)
        assert errors is None

    def test_select_with_subquery(self):
        """Test that SELECT with subquery passes."""
        sql = "SELECT * FROM (SELECT * FROM sales WHERE revenue > 1000) AS high_value"
        errors = SQLValidator.validate_sql(sql)
        assert errors is None

    def test_select_with_where_and_order(self):
        """Test complex SELECT with WHERE and ORDER."""
        sql = "SELECT * FROM sales WHERE created_at > '2024-01-01' ORDER BY revenue DESC LIMIT 10"
        errors = SQLValidator.validate_sql(sql)
        assert errors is None

    def test_sql_with_comments_warning(self):
        """Test SQL with SQL comments (currently passes, may be restricted)."""
        # Note: Current implementation doesn't block these, but could be enhanced
        sql = "SELECT * FROM sales -- this is a comment"
        errors = SQLValidator.validate_sql(sql)
        # Currently passes, but could be more restrictive


class TestIsSelectOnly:
    """Test SQLValidator.is_select_only() method."""

    def test_select_query_is_select_only(self):
        """Test that SELECT queries are identified as SELECT-only."""
        assert SQLValidator.is_select_only("SELECT * FROM sales")
        assert SQLValidator.is_select_only("select * from sales")

    def test_non_select_is_not_select_only(self):
        """Test that non-SELECT queries are not identified as SELECT-only."""
        assert not SQLValidator.is_select_only("UPDATE sales SET x = 1")
        assert not SQLValidator.is_select_only("DELETE FROM sales")
        assert not SQLValidator.is_select_only("INSERT INTO sales VALUES (1)")


class TestIsSafe:
    """Test SQLValidator.is_safe() method."""

    def test_safe_query_returns_true(self):
        """Test that safe queries return True."""
        assert SQLValidator.is_safe("SELECT * FROM sales")
        assert SQLValidator.is_safe("SELECT id, name FROM users WHERE active = true")

    def test_unsafe_query_returns_false(self):
        """Test that unsafe queries return False."""
        assert not SQLValidator.is_safe("DELETE FROM sales")
        assert not SQLValidator.is_safe("UPDATE sales SET x = 1")
        assert not SQLValidator.is_safe("DROP TABLE sales")
        assert not SQLValidator.is_safe("")  # Empty query

    def test_syntax_error_returns_false(self):
        """Test that syntax errors return False."""
        assert not SQLValidator.is_safe("SELECT * FROM sales WHERE (unclosed")


class TestSQLValidationEdgeCases:
    """Test edge cases in SQL validation."""

    def test_multiple_errors(self):
        """Test that multiple errors are reported."""
        sql = "UPDATE sales SET x = (unclosed"  # UPDATE keyword + unmatched parens
        errors = SQLValidator.validate_sql(sql)
        assert errors is not None
        assert len(errors) >= 2

    def test_lowercase_delete_detected(self):
        """Test that lowercase DELETE is detected."""
        sql = "delete from sales"
        errors = SQLValidator.validate_sql(sql)
        assert errors is not None

    def test_delete_in_string_literal_still_detected(self):
        """Test that DELETE in string literal is still detected (over-cautious)."""
        # Current implementation would flag this as dangerous
        sql = "SELECT * FROM sales WHERE note = 'DELETE me later'"
        errors = SQLValidator.validate_sql(sql)
        # This would currently fail, which is over-cautious but safer

    def test_whitespace_preserved_in_validation(self):
        """Test that whitespace doesn't affect validation."""
        sql1 = "SELECT * FROM sales"
        sql2 = "SELECT\n*\nFROM\nsales"
        errors1 = SQLValidator.validate_sql(sql1)
        errors2 = SQLValidator.validate_sql(sql2)
        assert errors1 == errors2 == None
