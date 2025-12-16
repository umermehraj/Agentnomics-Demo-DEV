"""
Sprint 1-2: LanGraph State Machine
Sprint 1: SQL generation, validation, execution with retry logic
Sprint 2: Chart generation, summarization, multi-response output formatting
"""

import logging
import os
from langgraph.graph import StateGraph, START, END

from sql_agent.agents.state import AgentState
from sql_agent.agents.nodes import (
    query_intake_node,
    query_planning_node,
    sql_generation_node,
    sql_validation_node,
    sql_execution_node,
    determine_chart_needed_node,
    chart_generation_node,
    summarization_node,
    output_formatting_node,
    initialize_metaquery_manager,
)

logger = logging.getLogger(__name__)


def should_retry_sql_validation(state: AgentState) -> bool:
    """
    Conditional edge after sql_validation:
    Should we retry SQL generation or proceed to execution?

    Returns True if:
    - There are validation errors AND
    - We haven't exceeded max attempts (3)

    Returns False to proceed to sql_execution.
    """
    if state.get("sql_validation_errors") and state["sql_attempt_num"] < 3:
        logger.info(f"SQL validation failed, retrying (attempt {state['sql_attempt_num']}/3)")
        return True
    return False


def should_retry_sql_execution(state: AgentState) -> bool:
    """
    Conditional edge after sql_execution:
    Should we retry SQL generation on execution error?

    Returns True if:
    - There's an error AND
    - We haven't exceeded max attempts (3)

    Returns False to proceed to error handling or end.
    """
    if state.get("error") and state["sql_attempt_num"] < 3:
        logger.info(f"SQL execution failed, retrying (attempt {state['sql_attempt_num']}/3)")
        # Clear error flag to retry
        state["error"] = None
        state["should_retry"] = True
        return True
    return False


def is_fatal_error(state: AgentState) -> bool:
    """Check if there's a fatal error that can't be retried."""
    return state.get("error") is not None


def should_route_to_verification(state: AgentState) -> str:
    """
    Conditional edge after sql_execution (Sprint 3):
    Route to query_planning for verification OR to output formatting.

    Returns:
    - "query_planning": Results need verification (planning_attempt exists)
    - "determine_chart_needed": Skip verification, go to output
    """
    # Only route to verification if we have initial planning
    planning_attempt = state.get("planning_attempt", 0)
    if planning_attempt > 0 and planning_attempt <= 3:
        logger.info(f"[ROUTING] Routing to query_planning for verification (attempt {planning_attempt})")
        return "query_planning"

    logger.info("[ROUTING] No verification needed, routing to output formatting")
    return "determine_chart_needed"


def should_continue_after_verification(state: AgentState) -> str:
    """
    Conditional edge after query_planning verification (Sprint 3):
    Should we retry SQL generation or proceed to output formatting?

    Returns:
    - "sql_generation": Results incomplete, need follow-up query
    - "determine_chart_needed": Results complete, proceed to output
    """
    if state.get("query_complete", False):
        logger.info("[ROUTING] Query complete, proceeding to output formatting")
        return "determine_chart_needed"
    else:
        logger.info("[ROUTING] Query incomplete, routing to sql_generation for follow-up")
        return "sql_generation"


def should_generate_chart(state: AgentState) -> bool:
    """
    Conditional edge after determine_chart_needed_node:
    Should we generate a chart or skip to summarization?

    Returns True if chart generation is recommended.
    Returns False to skip chart generation.
    """
    needs_chart = state.get("needs_chart", False)
    if needs_chart:
        logger.info("[ROUTING] Chart generation enabled")
        return True
    logger.info("[ROUTING] Chart generation disabled")
    return False


def should_skip_summarization(state: AgentState) -> str:
    """
    Conditional edge after chart_generation:
    Route to output_formatting if skip_summarization=True,
    otherwise route to summarization.

    Returns:
    - "output_formatting": Skip summarization (fast mode for tiles)
    - "summarization": Normal flow with text summarization
    """
    if state.get("skip_summarization", False):
        logger.info("[ROUTING] Skipping summarization (skip_summarization=True)")
        return "output_formatting"
    logger.info("[ROUTING] Proceeding to summarization")
    return "summarization"


def build_sql_agent_graph() -> object:
    """
    Sprint 1-3: Build LanGraph state machine with SQL generation, query planning, and output formatting

    Nodes:
    - query_intake: Parse question, load context
    - query_planning: Analyze question strategy & verify results (Sprint 3)
    - sql_generation: Use MetaQuery to generate SQL
    - sql_validation: Validate SQL for safety
    - sql_execution: Execute SQL on database (automatic)
    - determine_chart_needed: Decide if charting is beneficial
    - chart_generation: Create ECharts config with data
    - summarization: Generate business-friendly text
    - output_formatting: Combine text + chart + table

    Flow:
    START
      -> query_intake
      -> query_planning (Pass 1: Initial planning)
      -> sql_generation
      -> sql_validation
      -> [if invalid & attempts < 3] -> sql_generation (retry)
      -> [if valid] -> sql_execution (AUTOMATIC)
      -> [if error & attempts < 3] -> sql_generation (retry)
      -> [if success] -> query_planning (Pass 2+: Verification)
      -> [if complete] -> determine_chart_needed
      -> [if incomplete] -> sql_generation (follow-up)
      -> [if chart needed] -> chart_generation
      -> summarization
      -> output_formatting
      -> END

    Args:
        None

    Returns:
        Compiled LanGraph graph object ready to invoke
    """
    graph = StateGraph(AgentState)

    # Add all Sprint 1 nodes
    graph.add_node("query_intake", query_intake_node)

    # Add Sprint 3 node
    graph.add_node("query_planning", query_planning_node)

    graph.add_node("sql_generation", sql_generation_node)
    graph.add_node("sql_validation", sql_validation_node)
    graph.add_node("sql_execution", sql_execution_node)

    # Add all Sprint 2 nodes
    graph.add_node("determine_chart_needed", determine_chart_needed_node)
    graph.add_node("chart_generation", chart_generation_node)
    graph.add_node("summarization", summarization_node)
    graph.add_node("output_formatting", output_formatting_node)

    # Main flow: START -> intake -> planning
    graph.add_edge(START, "query_intake")
    graph.add_edge("query_intake", "query_planning")
    # query_planning -> sql_generation (conditional, defined below)
    graph.add_edge("sql_generation", "sql_validation")

    # After validation: retry on error OR proceed to execution
    graph.add_conditional_edges(
        "sql_validation",
        should_retry_sql_validation,
        {
            True: "sql_generation",    # Validation failed: retry SQL generation
            False: "sql_execution"     # Validation passed: execute SQL (automatic)
        }
    )

    # After execution: retry on error OR route to verification
    def route_after_execution(state: AgentState) -> str:
        """Route after SQL execution: retry, verify, or output."""
        # First check if there's an error to retry
        if should_retry_sql_execution(state):
            return "sql_generation"  # Retry SQL generation
        # Otherwise, check if verification is needed
        return should_route_to_verification(state)

    graph.add_conditional_edges(
        "sql_execution",
        route_after_execution,
        {
            "sql_generation": "sql_generation",      # Execution failed: retry
            "query_planning": "query_planning",      # Execute success: verify results
            "determine_chart_needed": "determine_chart_needed"  # Skip verification: output
        }
    )

    # After query_planning (both initial and verification): decide next step
    def route_after_planning(state: AgentState) -> str:
        """Route after query planning (initial or verification)."""
        planning_attempt = state.get("planning_attempt", 0)

        # If this is initial planning (attempt 1), proceed to SQL generation
        if planning_attempt == 1:
            return "sql_generation"

        # If this is verification (attempt > 1), check if query is complete
        if planning_attempt > 1:
            if state.get("query_complete", False):
                return "determine_chart_needed"  # Query complete, proceed to output
            else:
                return "sql_generation"  # Query incomplete, follow-up query needed

        # Fallback
        return "sql_generation"

    graph.add_conditional_edges(
        "query_planning",
        route_after_planning,
        {
            "sql_generation": "sql_generation",      # Initial planning or incomplete: generate SQL
            "determine_chart_needed": "determine_chart_needed"  # Verification complete: output
        }
    )

    # After determine_chart: generate chart OR skip summarization if needed
    def route_after_chart_decision(state: AgentState) -> str:
        """
        Route based on chart need and skip_summarization flag.

        Returns:
        - "chart_generation": Chart is needed
        - "output_formatting": No chart and skip_summarization is True
        - "summarization": No chart and skip_summarization is False
        """
        needs_chart = should_generate_chart(state)
        skip_summary = state.get("skip_summarization", False)

        if needs_chart:
            return "chart_generation"
        elif skip_summary:
            return "output_formatting"  # No chart, skip summary
        else:
            return "summarization"  # No chart, run summary

    graph.add_conditional_edges(
        "determine_chart_needed",
        route_after_chart_decision,
        {
            "chart_generation": "chart_generation",
            "summarization": "summarization",
            "output_formatting": "output_formatting"
        }
    )

    # After chart generation: skip summarization if flag is set
    graph.add_conditional_edges(
        "chart_generation",
        should_skip_summarization,
        {
            "summarization": "summarization",
            "output_formatting": "output_formatting"
        }
    )

    # Summarization -> output formatting
    graph.add_edge("summarization", "output_formatting")

    # Output formatting -> END
    graph.add_edge("output_formatting", END)

    # Compile and return
    compiled_graph = graph.compile()

    logger.info("✓ SQL agent graph built successfully (Sprint 1-2 flow with charts)")
    return compiled_graph


class SQLAgent:
    """
    Sprint 1: SQL Agent Wrapper

    Convenient wrapper around the LanGraph graph for running queries.
    """

    def __init__(self):
        """Initialize agent with compiled graph."""
        # Initialize MetaQueryManager if not already initialized
        try:
            from sql_agent.metaquery import MetaQueryManager as MetaQueryManagerClass

            # Build minimal config for MetaQueryManager
            config = {
                "openai_api_key": os.getenv("OPENAI_API_KEY", ""),
                "model": "gpt-4o-mini",
                "temperature": 0.0,
                "base_path": "./metaquery_data",
                "max_tokens": 4096
            }

            # Initialize MetaQueryManager class
            MetaQueryManagerClass.initialize(config)

            # Register it in nodes module
            initialize_metaquery_manager(MetaQueryManagerClass)

            logger.info("✓ MetaQueryManager initialized successfully")
        except Exception as e:
            logger.warning(f"MetaQueryManager initialization failed: {e}")
            logger.warning("SQL generation will use fallback methods")

        self.graph = build_sql_agent_graph()
        logger.info("SQLAgent initialized")

    def run(self, user_query: str, conversation_id: int = 1, agent_id: int = 1, table_name: str = None, skip_summarization: bool = False, recursion_limit: int = 100) -> AgentState:
        """
        Run the agent on a user query.

        Args:
            user_query: Natural language question
            conversation_id: Which conversation (default 1 for single-turn)
            agent_id: Which agent to use (default 1)
            table_name: Which table to query (routes to specific MetaQuery instance)
            skip_summarization: Skip text summarization for faster responses (default False)
            recursion_limit: Maximum recursion depth for the graph (default 100)

        Returns:
            Final AgentState after execution
        """
        from sql_agent.agents.state import create_empty_state

        # Create initial state
        state = create_empty_state(
            user_query=user_query,
            conversation_id=conversation_id,
            agent_id=agent_id,
            table_name=table_name
        )

        # Set the skip_summarization flag
        state["skip_summarization"] = skip_summarization

        logger.info(f"Running agent on query: {user_query[:100]}")
        if skip_summarization:
            logger.info("  skip_summarization=True (fast mode)")

        # Run graph to completion with specified recursion limit
        final_state = self.graph.invoke(state, {"recursion_limit": recursion_limit})

        logger.info(f"Agent execution complete. Trace: {len(final_state['execution_trace'])} steps")

        return final_state
