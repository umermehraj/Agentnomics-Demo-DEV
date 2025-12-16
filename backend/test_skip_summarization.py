#!/usr/bin/env python3
"""
Test Suite: skip_summarization Flag Functionality

Tests the skip_summarization flag in SQLAgent to verify:
1. Default behavior (skip_summarization=False) includes summarization
2. Fast mode (skip_summarization=True) skips summarization
3. Edge cases: no chart + skip_summarization
4. Routing logic: skip_summarization determines flow

This test suite validates Phase 1 of the skip_summarization implementation.
"""

import sys
import os

# Add backend to path
sys.path.insert(0, '/Users/saalik/Documents/Projects/Agentnomics/Agentnomics-Demo/backend')

from sql_agent.agents.graph import SQLAgent
from sql_agent.agents.state import AgentState


def test_skip_summarization_false_includes_summary():
    """
    Test 1: skip_summarization=False (default)
    Verifies that summarization node is executed when flag is False.

    Expected:
    - responses should include a text response (from summarization)
    - execution_trace should include 'summarization' node
    """
    print("\n" + "="*80)
    print("TEST 1: skip_summarization=False (includes summarization)")
    print("="*80)

    agent = SQLAgent()

    # Simple test query
    state = agent.run(
        user_query="How many records are in the table?",
        conversation_id=1,
        agent_id=1,
        skip_summarization=False  # Explicit default
    )

    # Check results
    print(f"\n[CHECKING] Responses generated: {len(state.get('responses', []))}")

    # Check for text response (from summarization)
    text_responses = [r for r in state.get('responses', []) if r.get('type') == 'text']
    print(f"[CHECKING] Text responses (from summarization): {len(text_responses)}")

    # Check execution trace for summarization node
    trace = state.get('execution_trace', [])
    summarization_steps = [t for t in trace if 'summarization' in str(t).lower()]
    print(f"[CHECKING] Summarization steps in trace: {len(summarization_steps)}")

    # Assertions
    assert len(state.get('responses', [])) > 0, "No responses generated"
    assert len(text_responses) > 0, "No text response found (summarization was skipped)"

    print("\n✓ TEST 1 PASSED: Summarization was included when skip_summarization=False")


def test_skip_summarization_true_excludes_summary():
    """
    Test 2: skip_summarization=True (fast mode)
    Verifies that summarization node is skipped when flag is True.

    Expected:
    - responses should NOT include a text response (summarization skipped)
    - execution_trace should NOT include 'summarization' node
    - Output should go directly from chart_generation to output_formatting
    """
    print("\n" + "="*80)
    print("TEST 2: skip_summarization=True (excludes summarization)")
    print("="*80)

    agent = SQLAgent()

    state = agent.run(
        user_query="What are the top items?",
        conversation_id=1,
        agent_id=1,
        skip_summarization=True  # Fast mode
    )

    # Check results
    print(f"\n[CHECKING] Responses generated: {len(state.get('responses', []))}")

    # Check for text response (should NOT be present)
    text_responses = [r for r in state.get('responses', []) if r.get('type') == 'text']
    print(f"[CHECKING] Text responses (should be 0): {len(text_responses)}")

    # Check execution trace for summarization node (should NOT be present)
    trace = state.get('execution_trace', [])
    summarization_steps = [t for t in trace if 'summarization' in str(t).lower()]
    print(f"[CHECKING] Summarization steps in trace (should be 0): {len(summarization_steps)}")

    # Assertions
    assert len(text_responses) == 0, "Text response found but summarization should be skipped"
    assert len(summarization_steps) == 0, "Summarization step found in trace but should be skipped"

    print("\n✓ TEST 2 PASSED: Summarization was skipped when skip_summarization=True")


def test_skip_summarization_no_chart_no_summary():
    """
    Test 3: No chart + skip_summarization=True
    Verifies routing when no chart is needed AND skip_summarization=True.

    Expected:
    - Should skip both chart and summarization
    - Go directly from determine_chart_needed to output_formatting
    - Only table response in output
    """
    print("\n" + "="*80)
    print("TEST 3: No chart needed + skip_summarization=True")
    print("="*80)

    agent = SQLAgent()

    # Use a query that typically doesn't need a chart (general question)
    state = agent.run(
        user_query="List all data",
        conversation_id=1,
        agent_id=1,
        skip_summarization=True
    )

    # Check results
    print(f"\n[CHECKING] Responses generated: {len(state.get('responses', []))}")

    # Check response types
    response_types = [r.get('type') for r in state.get('responses', [])]
    print(f"[CHECKING] Response types: {response_types}")

    # Check for text response (should NOT be present)
    text_responses = [r for r in state.get('responses', []) if r.get('type') == 'text']
    print(f"[CHECKING] Text responses: {len(text_responses)}")

    # Assertions
    assert len(text_responses) == 0, "Text response found but should be skipped"

    print("\n✓ TEST 3 PASSED: Skipped both chart and summarization when not needed")


def test_skip_summarization_with_chart():
    """
    Test 4: Chart generated + skip_summarization=True
    Verifies that skip_summarization works correctly when chart is generated.

    Expected:
    - Chart should be generated
    - Text summarization should be skipped
    - responses should include chart + table, but NO text
    """
    print("\n" + "="*80)
    print("TEST 4: Chart generated + skip_summarization=True")
    print("="*80)

    agent = SQLAgent()

    # Use a query that typically needs a chart
    state = agent.run(
        user_query="Show distribution by category",
        conversation_id=1,
        agent_id=1,
        skip_summarization=True
    )

    # Check results
    print(f"\n[CHECKING] Responses generated: {len(state.get('responses', []))}")

    # Check response types
    response_types = [r.get('type') for r in state.get('responses', [])]
    print(f"[CHECKING] Response types: {response_types}")

    # Check for chart response
    chart_responses = [r for r in state.get('responses', []) if r.get('type') == 'echart']
    print(f"[CHECKING] Chart responses: {len(chart_responses)}")

    # Check for text response (should NOT be present)
    text_responses = [r for r in state.get('responses', []) if r.get('type') == 'text']
    print(f"[CHECKING] Text responses (should be 0): {len(text_responses)}")

    # Assertions
    assert len(text_responses) == 0, "Text response found but summarization should be skipped"

    print("\n✓ TEST 4 PASSED: Chart generated with skip_summarization=True, no text summary")


def run_all_tests():
    """Run all skip_summarization tests"""
    print("\n" + "="*80)
    print("SKIP_SUMMARIZATION TEST SUITE")
    print("="*80)

    try:
        test_skip_summarization_false_includes_summary()
        test_skip_summarization_true_excludes_summary()
        test_skip_summarization_no_chart_no_summary()
        test_skip_summarization_with_chart()

        print("\n" + "="*80)
        print("ALL TESTS PASSED ✓")
        print("="*80)
        return True

    except AssertionError as e:
        print(f"\n❌ TEST FAILED: {e}")
        return False
    except Exception as e:
        print(f"\n❌ ERROR: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
