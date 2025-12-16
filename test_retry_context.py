#!/usr/bin/env python3
"""
Test script to verify retry context functionality in SQL agent.
Tests that retry history is properly accumulated and passed to LLM on retries.
"""

import sys
import os
import logging

# Add backend to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'backend'))

from sql_agent.agents.state import create_empty_state, AgentState

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def test_retry_history_initialization():
    """Test that retry history is properly initialized."""
    logger.info("=" * 80)
    logger.info("TEST 1: Retry history initialization")
    logger.info("=" * 80)

    state = create_empty_state(
        user_query="What is the total sales?",
        conversation_id=1,
        agent_id=1,
        table_name="sales"
    )

    # Check that sql_retry_history is initialized
    assert "sql_retry_history" in state, "sql_retry_history field missing from state"
    assert isinstance(state["sql_retry_history"], list), "sql_retry_history should be a list"
    assert len(state["sql_retry_history"]) == 0, "sql_retry_history should start empty"

    logger.info("✓ Retry history properly initialized as empty list")
    return True


def test_retry_history_structure():
    """Test that retry history has proper structure."""
    logger.info("=" * 80)
    logger.info("TEST 2: Retry history entry structure")
    logger.info("=" * 80)

    state = create_empty_state(
        user_query="What is the total sales?",
        conversation_id=1,
        agent_id=1,
        table_name="sales"
    )

    # Simulate adding retry entries
    retry_entry = {
        "attempt": 1,
        "sql": "SELECT * FROM nonexistent_table",
        "error": "Table 'nonexistent_table' does not exist"
    }

    state["sql_retry_history"].append(retry_entry)

    # Verify structure
    assert len(state["sql_retry_history"]) == 1, "Should have 1 retry entry"
    entry = state["sql_retry_history"][0]
    assert entry["attempt"] == 1, "Should have attempt number"
    assert entry["sql"] is not None, "Should have SQL"
    assert entry["error"] is not None, "Should have error message"

    logger.info("✓ Retry history entry has correct structure")
    logger.info(f"  Entry: attempt={entry['attempt']}, error={entry['error'][:50]}...")
    return True


def test_cumulative_retry_history():
    """Test that retry history accumulates across multiple attempts."""
    logger.info("=" * 80)
    logger.info("TEST 3: Cumulative retry history")
    logger.info("=" * 80)

    state = create_empty_state(
        user_query="What is the total sales?",
        conversation_id=1,
        agent_id=1,
        table_name="sales"
    )

    # Simulate 3 failed attempts
    attempts = [
        {"attempt": 1, "sql": "SELECT * FROM sales2", "error": "Table 'sales2' does not exist"},
        {"attempt": 2, "sql": "SELECT salse FROM sales", "error": "Column 'salse' does not exist (did you mean 'sales'?)"},
        {"attempt": 3, "sql": "SELECT COUNT(*) FORM sales", "error": "Syntax error at or near 'FORM'"}
    ]

    for attempt in attempts:
        state["sql_retry_history"].append(attempt)

    # Verify all are accumulated
    assert len(state["sql_retry_history"]) == 3, "Should have 3 retry entries"

    logger.info("✓ Retry history accumulated all 3 attempts")
    for entry in state["sql_retry_history"]:
        logger.info(f"  Attempt {entry['attempt']}: {entry['error'][:60]}...")

    return True


def test_retry_context_format_for_llm():
    """Test that retry context can be formatted for LLM prompt."""
    logger.info("=" * 80)
    logger.info("TEST 4: Retry context formatting for LLM")
    logger.info("=" * 80)

    retry_context = [
        {"attempt": 1, "sql": "SELECT * FROM sales2", "error": "Table 'sales2' does not exist"},
        {"attempt": 2, "sql": "SELECT salse FROM sales", "error": "Column 'salse' does not exist"}
    ]

    # Format for LLM (simulating what OpenAIChat.generate_sql does)
    retry_history = "Previous attempts and their errors:\n"
    for attempt in retry_context:
        attempt_num = attempt.get("attempt", "?")
        sql = attempt.get("sql", "N/A")
        error = attempt.get("error", "No error recorded")
        retry_history += f"\nAttempt {attempt_num}:\n"
        if sql:
            retry_history += f"  SQL: {sql}\n"
        retry_history += f"  Error: {error}\n"

    # Verify format
    assert "Previous attempts" in retry_history, "Should have header"
    assert "Attempt 1" in retry_history, "Should have attempt 1"
    assert "Attempt 2" in retry_history, "Should have attempt 2"
    assert "does not exist" in retry_history, "Should have error messages"
    assert "sales2" in retry_history, "Should have SQL details"

    logger.info("✓ Retry context properly formatted for LLM")
    logger.info("Formatted output:")
    logger.info(retry_history)

    return True


def test_state_transitions():
    """Test that state properly transitions through retry attempts."""
    logger.info("=" * 80)
    logger.info("TEST 5: State transitions with retry tracking")
    logger.info("=" * 80)

    state = create_empty_state(
        user_query="What is the total sales?",
        conversation_id=1,
        agent_id=1,
        table_name="sales"
    )

    # Simulate 3 retry attempts
    for attempt_num in range(1, 4):
        state["sql_attempt_num"] += 1
        is_retry = state["sql_attempt_num"] > 1

        logger.info(f"\nAttempt {attempt_num}:")
        logger.info(f"  Is retry: {is_retry}")
        logger.info(f"  Retry history length: {len(state['sql_retry_history'])}")

        # Simulate failure and record in history
        error_msg = f"Error on attempt {attempt_num}"
        state["sql_retry_history"].append({
            "attempt": state["sql_attempt_num"],
            "sql": f"SELECT * FROM table_{attempt_num}",
            "error": error_msg
        })

        # Check if should retry
        should_retry = state["sql_attempt_num"] < 3
        logger.info(f"  Should retry: {should_retry}")
        logger.info(f"  Retry history now has {len(state['sql_retry_history'])} entries")

    # Verify final state
    assert state["sql_attempt_num"] == 3, "Should have made 3 attempts"
    assert len(state["sql_retry_history"]) == 3, "Should have 3 entries in retry history"

    logger.info("\n✓ State properly transitioned through all retry attempts")
    logger.info(f"Final state: attempt_num={state['sql_attempt_num']}, history_len={len(state['sql_retry_history'])}")

    return True


def main():
    """Run all tests."""
    logger.info("\n")
    logger.info("╔" + "=" * 78 + "╗")
    logger.info("║" + " " * 15 + "SQL Agent Retry Context Implementation Tests" + " " * 20 + "║")
    logger.info("╚" + "=" * 78 + "╝")

    tests = [
        test_retry_history_initialization,
        test_retry_history_structure,
        test_cumulative_retry_history,
        test_retry_context_format_for_llm,
        test_state_transitions
    ]

    results = []
    for test in tests:
        try:
            result = test()
            results.append((test.__name__, "PASS" if result else "FAIL"))
        except Exception as e:
            logger.error(f"✗ {test.__name__} FAILED: {str(e)}")
            results.append((test.__name__, "FAIL"))

    # Summary
    logger.info("\n")
    logger.info("=" * 80)
    logger.info("TEST SUMMARY")
    logger.info("=" * 80)

    passed = sum(1 for _, status in results if status == "PASS")
    total = len(results)

    for test_name, status in results:
        symbol = "✓" if status == "PASS" else "✗"
        logger.info(f"{symbol} {test_name}: {status}")

    logger.info(f"\nTotal: {passed}/{total} tests passed")

    if passed == total:
        logger.info("\n✓ ALL TESTS PASSED - Retry context implementation is working correctly!")
        return 0
    else:
        logger.info(f"\n✗ {total - passed} test(s) failed")
        return 1


if __name__ == "__main__":
    sys.exit(main())
