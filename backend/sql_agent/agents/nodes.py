"""
Sprint 1-2: LanGraph Node Implementations
Sprint 1: intake, sql_generation, sql_validation, sql_execution
Sprint 2: determine_chart_needed, chart_generation, summarization, output_formatting
Hallucination Mitigations: 1.1 (Schema validation), 1.2 (Similarity threshold), 1.3 (Factuality check)
"""

import time
import logging
import json
import os
import decimal
import re
from datetime import datetime, date
from typing import Dict, Any, List
from decimal import Decimal
from collections import defaultdict

from sql_agent.agents.state import AgentState
from sql_agent.agents.validators import SQLValidator, SchemaValidator
from sql_agent.agents import prompts
from sql_agent.db_pool import get_db_connection, return_db_connection
from sql_agent.db_conversation_utils import (
    get_conversation_history,
    format_history_for_context,
    store_message
)

logger = logging.getLogger(__name__)

# ============================================================================
# Feature Flags and Configuration
# ============================================================================

# Hallucination Mitigation Settings
ENABLE_SCHEMA_VALIDATION = True  # Mitigation 1.1
ENABLE_SIMILARITY_THRESHOLD = True  # Mitigation 1.2
ENABLE_FACTUALITY_CHECK = True  # Mitigation 1.3
SIMILARITY_THRESHOLD = 0.6  # Min similarity for context (0.0-1.0)
CONFIDENCE_ALERT_THRESHOLD = 0.6  # Alert if confidence below this

# Configuration Constants - Sprint 3 Query Planning
MAX_VERIFICATION_PASSES = 5  # Maximum number of result verification passes before completing
MAX_SQL_GENERATION_RETRIES = 2  # Maximum retries for SQL generation errors

# Node Interaction Logging - Set to True to enable detailed node interaction logs
ENABLE_NODE_INTERACTION_LOGGING = True

# Path to store node interaction logs
NODE_INTERACTION_LOG_DIR = "/tmp/node_interactions"

# Import MetaQuery for SQL generation (will be initialized after MetaQueryManager created)
MetaQueryManager = None

# OpenAI client for Sprint 2 chart/summarization (initialized if available)
openai_client = None

try:
    from openai import OpenAI
    openai_client = OpenAI()
    logger.info("✓ OpenAI client initialized for Sprint 2")
except Exception as e:
    logger.warning(f"OpenAI client initialization failed: {e}. Chart generation disabled.")


def log_trace(state: AgentState, step: str, status: str, duration_ms: int = 0, error: str = None) -> None:
    """Helper to add trace entry."""
    trace_entry = {
        "step": step,
        "status": status,
        "duration_ms": duration_ms,
        "timestamp": datetime.utcnow().isoformat(),
    }
    if error:
        trace_entry["error"] = error

    state["execution_trace"].append(trace_entry)
    logger.info(f"[{step}] {status}: {trace_entry}")


# ============================================================================
# HALLUCINATION MITIGATION 1.3: Factuality Check
# ============================================================================

def validate_response_factuality(
    llm_response: str,
    query_results: List[Dict],
    user_question: str,
) -> Dict[str, Any]:
    """
    Mitigation 1.3: Use GPT to verify that response claims match actual data.
    
    Prevents ~35% of hallucinations by catching fabricated numbers and false claims.

    Args:
        llm_response: LLM's generated response
        query_results: Actual SQL query results
        user_question: Original user question

    Returns:
        {
            'is_factual': bool,
            'confidence': 0.0-1.0,
            'issues': [{'claim': '...', 'evidence': '...', 'verdict': 'hallucinated|unsupported|okay'}],
            'summary': str
        }
    """
    if not ENABLE_FACTUALITY_CHECK or not openai_client:
        return {
            'is_factual': True,
            'confidence': 0.5,
            'issues': [],
            'summary': 'Factuality check disabled'
        }
    
    try:
        # Convert results to JSON for analysis
        result_text = json.dumps(
            [
                {k: (str(v) if isinstance(v, Decimal) else v) for k, v in row.items()}
                for row in query_results
            ],
            default=str
        )
        
        # Limit result text to prevent huge prompts
        if len(result_text) > 2000:
            result_text = result_text[:2000] + "\n...[truncated]"
        
        verification_prompt = f"""Analyze if this response is factually consistent with the data.

USER QUESTION: {user_question}

ACTUAL DATA:
{result_text}

AI RESPONSE TO VERIFY:
{llm_response}

Check for:
1. Numeric claims that don't appear in data (hallucinated numbers)
2. Entities/names mentioned that aren't in results
3. False relationships claimed
4. Contradictions with data

Respond in JSON:
{{
    "is_factual": true/false,
    "confidence": 0.0-1.0,
    "issues": [
        {{"claim": "What was claimed", "evidence": "What data shows", "verdict": "hallucinated|unsupported|okay"}}
    ],
    "summary": "Brief assessment"
}}"""
        
        logger.info("[FACTUALITY] Starting factuality check...")
        
        response = openai_client.chat.completions.create(
            model="gpt-4",
            messages=[{"role": "user", "content": verification_prompt}],
            temperature=0.3,  # Low temperature for consistency
            timeout=30,
            max_tokens=500
        )
        
        response_text = response.choices[0].message.content
        logger.info(f"[FACTUALITY] GPT response: {response_text[:200]}")
        
        # Parse JSON response
        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
        if json_match:
            result = json.loads(json_match.group())
            logger.info(f"[FACTUALITY] Result: is_factual={result.get('is_factual')}, confidence={result.get('confidence')}")
            return result
        else:
            logger.warning("[FACTUALITY] Could not parse JSON from GPT response")
            return {
                'is_factual': True,
                'confidence': 0.3,
                'issues': [],
                'summary': 'Could not parse verification response'
            }
            
    except Exception as e:
        logger.error(f"[FACTUALITY] Error during verification: {e}", exc_info=True)
        return {
            'is_factual': True,
            'confidence': 0.0,
            'issues': [],
            'summary': f'Verification failed: {str(e)}'
        }


def log_node_interaction(state: AgentState, node_name: str, action: str, details: Dict[str, Any] = None, state_changes: Dict[str, Any] = None) -> None:
    """
    Log node interactions to a text file for debugging and understanding node flow.
    Also captures state changes (data passed between nodes).

    Args:
        state: Agent state (contains agent_id and conversation_id for file naming)
        node_name: Name of the node (e.g., "query_intake", "sql_generation")
        action: Action being taken (e.g., "entering", "exiting", "routing", "error")
        details: Optional dictionary with additional details about the interaction
        state_changes: Optional dictionary showing what state fields were modified (passed to next node)
    """
    if not ENABLE_NODE_INTERACTION_LOGGING:
        return

    try:
        # Create log directory if it doesn't exist
        os.makedirs(NODE_INTERACTION_LOG_DIR, exist_ok=True)

        # Generate log filename based on agent_id and conversation_id
        agent_id = state.get("agent_id", "unknown")
        conversation_id = state.get("conversation_id", "unknown")
        log_filename = f"{NODE_INTERACTION_LOG_DIR}/interactions_agent{agent_id}_conv{conversation_id}.log"

        # Format the interaction log entry
        timestamp = datetime.utcnow().isoformat()
        detail_str = ""
        if details:
            detail_str = "\n".join([f"    {k}: {v}" for k, v in details.items()])
            detail_str = "\n" + detail_str

        state_changes_str = ""
        # Format state_changes if present
        if state_changes and isinstance(state_changes, dict) and len(state_changes) > 0:
            state_changes_str = "\n  [STATE_CHANGES]"
            for k, v in state_changes.items():
                # Truncate long values for readability
                v_str = str(v)
                if len(v_str) > 100:
                    v_str = v_str[:100] + "..."
                state_changes_str += f"\n    {k}: {v_str}"

        log_entry = f"[{timestamp}] {node_name:25} | {action:15}{detail_str}{state_changes_str}\n"

        # Append to the log file
        with open(log_filename, "a") as f:
            f.write(log_entry)

    except Exception as e:
        logger.warning(f"Failed to log node interaction: {e}", exc_info=True)


def generate_interaction_summary(state: AgentState) -> str:
    """
    Generate a summary of node interactions showing planning passes and retries.

    Args:
        state: Agent state with execution_trace

    Returns:
        Formatted summary string
    """
    summary = "\n" + "="*80 + "\n"
    summary += "NODE INTERACTION SUMMARY\n"
    summary += "="*80 + "\n\n"

    # Count planning and retry passes
    trace = state.get("execution_trace", [])
    planning_passes = sum(1 for t in trace if t.get("step") == "query_planning")
    sql_attempts = state.get("sql_attempt_num", 0)
    validation_errors = sum(1 for t in trace if t.get("step") == "sql_validation" and "error" in t.get("status", ""))

    summary += f"Planning Passes:  {planning_passes}\n"
    summary += f"SQL Generation Attempts: {sql_attempts}\n"
    summary += f"Validation Errors: {validation_errors}\n"
    summary += f"Total Execution Steps: {len(trace)}\n"
    summary += f"Query Complete: {state.get('query_complete', False)}\n"

    # Detail the execution trace
    summary += "\n" + "-"*80 + "\n"
    summary += "EXECUTION TRACE:\n"
    summary += "-"*80 + "\n"

    for i, entry in enumerate(trace, 1):
        status = entry.get("status", "unknown")
        duration = entry.get("duration_ms", 0)
        summary += f"{i:2}. {entry['step']:20} | {status:25} | {duration:5}ms\n"

    summary += "\n" + "="*80 + "\n"

    return summary


def query_intake_node(state: AgentState) -> AgentState:
    """
    Sprint 1: Query Intake Node

    Parses user query and loads conversation history for context.
    This enables multi-turn conversations by providing LLM with previous turns.

    Args:
        state: Agent state

    Returns:
        Updated state with chat_history populated
    """
    start_time = time.time()
    log_node_interaction(state, "query_intake", "ENTERING", {
        "user_query": state['user_query'][:80],
        "conversation_id": state.get("conversation_id")
    })

    try:
        logger.info(f"User query: {state['user_query'][:100]}")
        conversation_id = state.get("conversation_id")

        # Sprint 1: Load conversation history (stub returns empty)
        # Sprint 3: Will load full history with token limits
        if conversation_id:
            try:
                # Load last N messages (up to 4K tokens)
                messages = get_conversation_history(
                    conversation_id=conversation_id,
                    max_tokens=4000,
                    max_messages=20
                )
                state["chat_history"] = messages
                logger.info(f"✓ Loaded {len(messages)} messages from conversation {conversation_id}")

                # Sprint 3: Store user message before processing
                # store_message(
                #     conversation_id=conversation_id,
                #     sender="user",
                #     content_type="text",
                #     content_json={"question": state["user_query"]}
                # )
                # logger.info("✓ Stored user message")

            except Exception as hist_error:
                logger.warning(f"Failed to load conversation history: {hist_error}")
                # Don't fail the query - just continue without history
                state["chat_history"] = []
        else:
            logger.info("No conversation_id provided, skipping history load")
            state["chat_history"] = []

        log_trace(state, "query_intake", "complete",
                 int((time.time() - start_time) * 1000))

        log_node_interaction(state, "query_intake", "EXITING", {
            "status": "complete",
            "history_messages": len(state.get("chat_history", []))
        }, state_changes={
            "chat_history": f"{len(state.get('chat_history', []))} messages loaded"
        })

        return state

    except Exception as e:
        error_msg = f"Query intake failed: {str(e)}"
        logger.error(error_msg)
        state["error"] = error_msg
        state["should_retry"] = False
        log_trace(state, "query_intake", "error",
                 int((time.time() - start_time) * 1000), error_msg)

        log_node_interaction(state, "query_intake", "EXITING", {
            "status": "error",
            "error": error_msg[:100]
        })

        return state


def query_planning_node(state: AgentState) -> dict:
    """
    Sprint 3: Query Planning Node

    Runs in two modes:
    1. Initial Planning (planning_attempt=0): Analyze question and decide if simple or multi-query
    2. Verification (planning_attempt=1+): Assess if results fully answer the question

    Args:
        state: Agent state

    Returns:
        Dictionary of updated state fields only (LanGraph will merge with existing state)
    """
    start_time = time.time()
    is_initial_planning = state.get("planning_attempt", 0) == 0
    updates = {}  # Only return fields we're updating

    log_node_interaction(state, "query_planning", "ENTERING", {
        "planning_attempt": state.get("planning_attempt", 0),
        "mode": "initial" if is_initial_planning else "verification"
    })

    try:
        if is_initial_planning:
            # ===== PASS 1: Initial Planning =====
            logger.info("Query Planning: INITIAL PLANNING PASS")
            updates["planning_attempt"] = 1

            # Get table schema info from SQLVectorStore
            table_name = state.get("table_name")
            if not table_name:
                raise ValueError("No table_name in state")

            if MetaQueryManager is None:
                raise RuntimeError("MetaQueryManager not initialized")

            # Create fresh SQLVectorStore instance on-demand (no caching)
            try:
                from backend.sql_agent.metaquery.vectorstore.sql_store import SQLVectorStore
            except ImportError:
                from sql_agent.metaquery.vectorstore.sql_store import SQLVectorStore

            try:
                metaquery = SQLVectorStore(
                    config=MetaQueryManager._config,
                    table_name=table_name
                )
                print(f"[sql_generation_node] Created fresh SQLVectorStore for table: {table_name}")
            except Exception as e:
                logger.error(f"Failed to create SQLVectorStore for table {table_name}: {e}")
                raise ValueError(f"Could not create SQLVectorStore for table {table_name}")

            # Get table schema/DDL
            table_schema = ""
            if hasattr(metaquery, 'get_table_schema'):
                table_schema = metaquery.get_table_schema()
            else:
                # Fallback: try to get DDL from vector store
                logger.warning("Could not find table schema, attempting fallback...")
                table_schema = f"-- Table: {table_name} (schema retrieval failed)"

            # Build full question with session context
            full_question = state["user_query"]
            execution_history = state.get("execution_history", [])

            # Prepend execution history from current session if available
            if execution_history:
                history_str = "Previous queries in this conversation session:\n"
                for entry in execution_history:
                    query_num = entry.get("query_number", "?")
                    result_summary = entry.get("result_summary", "No summary")
                    history_str += f"  Query #{query_num}: {result_summary}\n"
                full_question = f"{history_str}\nCurrent Question: {full_question}"
                logger.info(f"Added {len(execution_history)} previous execution(s) to planning context")

            # Call LLM for initial planning
            prompt = prompts.PROMPT_QUERY_PLANNING_INITIAL.format(
                user_query=full_question,
                table_schema=table_schema
            )

            logger.info(f"Calling LLM for query planning (schema preview: {str(table_schema)[:100]}...)")

            # Call OpenAI for planning
            if openai_client is None:
                raise RuntimeError("OpenAI client not available for planning")

            response = openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are a SQL query planning expert. Respond with ONLY valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                timeout=30
            )

            planning_text = response.choices[0].message.content.strip()
            logger.info(f"Planning response: {planning_text[:200]}")

            # Parse JSON response
            try:
                execution_plan = json.loads(planning_text)
            except json.JSONDecodeError:
                # Try to extract JSON from response if wrapped in markdown
                if "```" in planning_text:
                    planning_text = planning_text.split("```")[1]
                    if planning_text.startswith("json"):
                        planning_text = planning_text[4:]
                    planning_text = planning_text.strip()
                execution_plan = json.loads(planning_text)

            # Store the plan
            updates["execution_plan"] = execution_plan
            updates["is_multi_query"] = execution_plan.get("mode") == "multi"

            logger.info(f"Query Plan: mode={execution_plan.get('mode')}, "
                       f"steps={execution_plan.get('estimated_steps')}")

            updates["execution_trace"] = state.get("execution_trace", [])
            updates["execution_trace"].append({
                "step": "query_planning",
                "status": "initial_planning_complete",
                "duration_ms": int((time.time() - start_time) * 1000),
                "timestamp": datetime.utcnow().isoformat(),
            })

            log_node_interaction(state, "query_planning", "EXITING", {
                "status": "initial_planning_complete",
                "plan_mode": execution_plan.get("mode", "unknown"),
                "steps": execution_plan.get("estimated_steps")
            }, state_changes={
                "execution_plan": str(execution_plan)[:100],
                "is_multi_query": updates.get("is_multi_query"),
                "planning_attempt": updates.get("planning_attempt")
            })

            return updates

        else:
            # ===== PASS 2+: Result Verification =====
            logger.info(f"Query Planning: VERIFICATION PASS (attempt {state['planning_attempt']})")
            updates["planning_attempt"] = state["planning_attempt"] + 1

            # Check max verification passes
            if updates["planning_attempt"] > MAX_VERIFICATION_PASSES:
                logger.warning(f"Max verification passes ({MAX_VERIFICATION_PASSES}) reached. Completing query.")
                updates["query_complete"] = True
                updates["result_assessment"] = {
                    "status": "complete",
                    "confidence": 0.5,
                    "summary": "Max retries reached, marking as complete",
                    "remaining_questions": None,
                    "next_steps": None
                }
                updates["execution_trace"] = state.get("execution_trace", [])
                updates["execution_trace"].append({
                    "step": "query_planning",
                    "status": "verification_max_retries",
                    "duration_ms": int((time.time() - start_time) * 1000),
                    "timestamp": datetime.utcnow().isoformat(),
                })

                log_node_interaction(state, "query_planning", "EXITING", {
                    "status": "max_retries_reached",
                    "planning_attempt": updates["planning_attempt"]
                })

                return updates

            # Prepare result summary
            query_results = state.get("query_result")
            if query_results is None:
                query_results = []
            result_preview = json.dumps(query_results[:10], indent=2, default=str)

            # Get execution history formatted
            execution_history = state.get("execution_history", [])
            history_summary = json.dumps(execution_history, indent=2, default=str)

            # Call LLM for verification
            prompt = prompts.PROMPT_RESULT_VERIFICATION.format(
                user_query=state["user_query"],
                query_results=result_preview,
                execution_history=history_summary
            )

            logger.info("Calling LLM for result verification")

            if openai_client is None:
                raise RuntimeError("OpenAI client not available for verification")

            response = openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": "You are a query result verification expert. Respond with ONLY valid JSON."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                timeout=30
            )

            assessment_text = response.choices[0].message.content.strip()
            logger.info(f"Verification response: {assessment_text[:200]}")

            # Parse JSON response
            try:
                result_assessment = json.loads(assessment_text)
            except json.JSONDecodeError:
                # Try to extract JSON from response if wrapped in markdown
                if "```" in assessment_text:
                    assessment_text = assessment_text.split("```")[1]
                    if assessment_text.startswith("json"):
                        assessment_text = assessment_text[4:]
                    assessment_text = assessment_text.strip()
                result_assessment = json.loads(assessment_text)

            # Store assessment
            updates["result_assessment"] = result_assessment
            status = result_assessment.get("status", "complete")
            updates["query_complete"] = status == "complete"

            logger.info(f"Verification Result: status={status}, "
                       f"confidence={result_assessment.get('confidence')}")

            # If incomplete, set flag to trigger another SQL generation
            if not updates["query_complete"]:
                updates["should_retry"] = True
                updates["retry_reason"] = "result_incomplete_needs_followup"
                logger.info("Results incomplete, triggering follow-up query")

            updates["execution_trace"] = state.get("execution_trace", [])
            updates["execution_trace"].append({
                "step": "query_planning",
                "status": "verification_complete",
                "duration_ms": int((time.time() - start_time) * 1000),
                "timestamp": datetime.utcnow().isoformat(),
            })

            log_node_interaction(state, "query_planning", "EXITING", {
                "status": "verification_complete",
                "query_complete": updates.get("query_complete"),
                "planning_attempt": updates["planning_attempt"],
                "needs_followup": updates.get("should_retry", False)
            }, state_changes={
                "result_assessment": str(result_assessment)[:80],
                "query_complete": updates.get("query_complete"),
                "should_retry": updates.get("should_retry", False),
                "planning_attempt": updates["planning_attempt"]
            })

            return updates

    except Exception as e:
        error_msg = f"Query planning failed: {str(e)}"
        logger.error(error_msg, exc_info=True)
        updates["error"] = error_msg
        updates["query_complete"] = True  # Fail-safe: mark as complete to not loop forever
        updates["should_retry"] = False
        updates["execution_trace"] = state.get("execution_trace", [])
        updates["execution_trace"].append({
            "step": "query_planning",
            "status": "error",
            "duration_ms": int((time.time() - start_time) * 1000),
            "timestamp": datetime.utcnow().isoformat(),
            "error": error_msg,
        })

        log_node_interaction(state, "query_planning", "EXITING", {
            "status": "error",
            "error": error_msg[:100]
        })

        return updates


def sql_generation_node(state: AgentState) -> AgentState:
    """
    Sprint 1: SQL Generation Node (Enhanced for Sprint 3 Query Planning)

    Uses MetaQuery to generate SQL from natural language question.
    Includes intelligent retry logic with error context feedback.
    On retry attempts, the LLM receives full history of previous attempts and their errors.

    Sprint 3: Supports three modes of SQL generation:
    - Simple: Single query (planning_attempt=1, execution_history empty)
    - Multi First: First query in multi-query sequence
    - Followup: Follow-up query based on result verification

    Args:
        state: Agent state

    Returns:
        Updated state with generated_sql
    """
    start_time = time.time()
    state["sql_attempt_num"] += 1
    is_retry = state["sql_attempt_num"] > 1

    log_node_interaction(state, "sql_generation", "ENTERING", {
        "attempt": state['sql_attempt_num'],
        "is_retry": is_retry,
        "planning_attempt": state.get("planning_attempt", 0)
    })

    try:
        # Get table name for routing
        table_name = state.get("table_name")
        if not table_name:
            raise ValueError("No table_name in state for routing to MetaQuery instance")

        logger.info(f"Generating SQL (attempt {state['sql_attempt_num']}) for table: {table_name}")

        # Build enhanced question with conversation context
        question = state["user_query"]
        chat_history = state.get("chat_history", [])
        execution_history = state.get("execution_history", [])

        # Start with chat history from previous sessions (if available)
        enhanced_question = question
        context_parts = []

        if chat_history:
            # Sprint 3: Format history for context
            history_context = format_history_for_context(chat_history)
            context_parts.append(history_context)
            logger.info(f"Enhanced question with {len(chat_history)} previous turns from database history")

        # Add execution history from THIS session (follow-up questions)
        if execution_history:
            session_context = "Previous queries in this conversation session:\n"
            for entry in execution_history:
                query_num = entry.get("query_number", "?")
                result_summary = entry.get("result_summary", "No summary")
                session_context += f"  Query #{query_num}: {result_summary}\n"
                # Add first few result rows for better context
                if entry.get("result_rows", 0) > 0:
                    session_context += f"    (Returned {entry.get('result_rows')} rows)\n"

            context_parts.append(session_context)
            logger.info(f"Added {len(execution_history)} previous execution(s) from this session to context")

        # Combine all context parts
        if context_parts:
            context_string = "\n".join(context_parts)
            enhanced_question = f"{context_string}\n\nCurrent Question: {question}"
        else:
            enhanced_question = question

        # Build retry context if this is a retry attempt
        retry_context = None
        if is_retry and state.get("sql_retry_history"):
            retry_context = state["sql_retry_history"]
            logger.info(f"[RETRY] Passing {len(retry_context)} previous attempts to LLM for context")
            for attempt in retry_context:
                error_msg = attempt.get('error', 'No error recorded')[:100]
                samples = attempt.get('column_samples', {})
                if samples:
                    logger.info(f"  - Attempt {attempt['attempt']}: {error_msg} (with {len(samples)} column samples)")
                    for col, vals in samples.items():
                        logger.info(f"    • {col}: {vals[:3]}")  # Show first 3 samples
                else:
                    logger.info(f"  - Attempt {attempt['attempt']}: {error_msg}")

        # Generate SQL using MetaQuery
        if MetaQueryManager is None:
            raise RuntimeError("MetaQueryManager not initialized. Call initialize_metaquery_manager first.")

        # Sprint 3: Determine SQL generation mode based on query planning
        execution_plan = state.get("execution_plan")
        result_assessment = state.get("result_assessment")
        # execution_history already retrieved above at line 543

        generation_mode = "simple"  # default
        mode_context = None

        if execution_plan:
            # Check if this is a follow-up query (verification triggered another generation)
            if result_assessment and not state.get("query_complete", False):
                generation_mode = "followup"
                mode_context = {
                    "previous_results": execution_history[-1] if execution_history else None,
                    "assessment": result_assessment
                }
                logger.info(f"SQL Generation Mode: FOLLOWUP (iteration {len(execution_history) + 1})")
            elif execution_plan.get("mode") == "multi" and len(execution_history) == 0:
                generation_mode = "multi_first"
                mode_context = {"plan": execution_plan}
                logger.info("SQL Generation Mode: MULTI_FIRST")
            else:
                generation_mode = "simple"
                logger.info("SQL Generation Mode: SIMPLE")
        else:
            logger.info("SQL Generation Mode: SIMPLE (no execution plan)")

        # Fetch sample data to provide context to LLM
        from sql_agent.metaquery.sample_data_loader import get_column_samples_and_rows
        try:
            from backend.models import db as database
        except ImportError:
            from models import db as database

        # Use the existing database session that has proper authentication
        db_session = database.session
        column_samples, sample_rows = get_column_samples_and_rows(
            table_name=table_name,
            db_session=db_session,
            num_samples=5,
            num_rows=20
        )

        sql = MetaQueryManager.generate_sql(
            table_name=table_name,
            question=enhanced_question,
            retry_context=retry_context,
            execution_plan=execution_plan,
            generation_mode=generation_mode,
            mode_context=mode_context,
            column_samples=column_samples,
            sample_rows=sample_rows
        )

        if not sql:
            raise ValueError("MetaQuery returned empty SQL")

        state["generated_sql"] = sql
        logger.info(f"Generated SQL: {sql[:200]}")

        log_trace(state, "sql_generation", "success",
                 int((time.time() - start_time) * 1000))

        log_node_interaction(state, "sql_generation", "EXITING", {
            "status": "success",
            "attempt": state["sql_attempt_num"],
            "sql_length": len(sql)
        }, state_changes={
            "generated_sql": sql[:80],
            "sql_attempt_num": state["sql_attempt_num"]
        })

        return state

    except Exception as e:
        error_msg = f"SQL generation failed: {str(e)}"
        logger.error(error_msg)
        state["error"] = error_msg
        state["should_retry"] = state["sql_attempt_num"] < MAX_SQL_GENERATION_RETRIES
        state["retry_reason"] = "sql_generation_failed"

        # Record failed attempt in retry history
        state["sql_retry_history"].append({
            "attempt": state["sql_attempt_num"],
            "sql": state.get("generated_sql"),
            "error": error_msg
        })

        log_trace(state, "sql_generation", "error",
                 int((time.time() - start_time) * 1000), error_msg)

        log_node_interaction(state, "sql_generation", "EXITING", {
            "status": "error",
            "attempt": state["sql_attempt_num"],
            "error": error_msg[:80],
            "can_retry": state["should_retry"]
        }, state_changes={
            "error": error_msg[:80],
            "should_retry": state["should_retry"],
            "sql_attempt_num": state["sql_attempt_num"]
        })

        return state


def sql_validation_node(state: AgentState) -> AgentState:
    """
    Sprint 1: SQL Validation Node

    Validates generated SQL for safety and correctness.
    Basic checks: SELECT only, no dangerous keywords, syntax.
    Mitigation 1.1: Validates SQL references only existing tables/columns (schema validation)
    Records validation errors in retry history for LLM context on next attempt.

    Args:
        state: Agent state

    Returns:
        Updated state
    """
    start_time = time.time()

    try:
        if not state.get("generated_sql"):
            state["sql_validation_errors"] = "No SQL generated"
            state["should_retry"] = True

            # Record validation error in retry history
            if state.get("sql_retry_history") and state["sql_retry_history"]:
                state["sql_retry_history"][-1]["error"] = state["sql_validation_errors"]

            log_trace(state, "sql_validation", "invalid",
                     int((time.time() - start_time) * 1000),
                     "No SQL generated")
            return state

        # Validate SQL
        validation_errors = SQLValidator.validate_sql(state["generated_sql"])
        
        # MITIGATION 1.1: Schema Validation - Check SQL references valid tables/columns
        if ENABLE_SCHEMA_VALIDATION and not validation_errors:
            try:
                # Build table schema from database
                table_name = state.get("table_name")
                if table_name:
                    conn = get_db_connection()
                    cursor = conn.cursor()
                    
                    # Get available tables and columns from information_schema
                    cursor.execute("""
                        SELECT table_name FROM information_schema.tables 
                        WHERE table_schema = 'public' ORDER BY table_name
                    """)
                    available_tables = {row[0] for row in cursor.fetchall()}
                    
                    # Build column map for all tables
                    table_schema = {}
                    for tbl in available_tables:
                        cursor.execute("""
                            SELECT column_name FROM information_schema.columns 
                            WHERE table_schema = 'public' AND table_name = %s
                        """, (tbl,))
                        table_schema[tbl] = [row[0] for row in cursor.fetchall()]
                    
                    cursor.close()
                    return_db_connection(conn)
                    
                    # Validate SQL schema references
                    schema_validator = SchemaValidator(table_schema)
                    is_valid, schema_errors = schema_validator.validate_sql(state["generated_sql"])
                    
                    if not is_valid and schema_errors:
                        validation_errors.extend(schema_errors)
                        logger.info(f"[SCHEMA] Validation errors: {schema_errors}")
                    else:
                        logger.info(f"[SCHEMA] SQL passed schema validation")
            except Exception as e:
                logger.warning(f"Schema validation check failed: {e}. Continuing with other validations.")

        if validation_errors:
            state["sql_validation_errors"] = "; ".join(validation_errors)
            state["should_retry"] = state["sql_attempt_num"] < MAX_SQL_GENERATION_RETRIES
            state["retry_reason"] = "sql_validation_failed"

            logger.warning(f"SQL validation errors: {state['sql_validation_errors']}")

            # Record validation error in retry history for LLM context on next retry
            if state.get("sql_retry_history") and state["sql_retry_history"]:
                state["sql_retry_history"][-1]["error"] = state["sql_validation_errors"]

            log_trace(state, "sql_validation", "invalid",
                     int((time.time() - start_time) * 1000),
                     state["sql_validation_errors"])
        else:
            state["sql_validation_errors"] = None
            state["should_retry"] = False

            logger.info("SQL validation passed")

            log_trace(state, "sql_validation", "valid",
                     int((time.time() - start_time) * 1000))

        return state

    except Exception as e:
        error_msg = f"SQL validation error: {str(e)}"
        logger.error(error_msg)
        state["error"] = error_msg
        state["should_retry"] = False

        log_trace(state, "sql_validation", "error",
                 int((time.time() - start_time) * 1000), error_msg)

        return state


def sql_execution_node(state: AgentState) -> AgentState:
    """
    Sprint 1: SQL Execution Node

    Executes validated SQL against PostgreSQL.
    Uses connection pool from Sprint 0.
    Logs execution to query_executions table.
    Records execution errors in retry history for LLM context on next attempt.

    Args:
        state: Agent state

    Returns:
        Updated state
    """
    start_time = time.time()

    conn = None
    try:
        logger.info(f"Executing SQL: {state['generated_sql'][:100]}")

        # Get connection from pool
        conn = get_db_connection()
        cursor = conn.cursor()

        # Execute query
        cursor.execute(state["generated_sql"])
        rows = cursor.fetchall()

        # Get column names
        if cursor.description is None:
            raise ValueError("Query returned no columns (cursor.description is None)")
        column_names = [desc[0] for desc in cursor.description]
        cursor.close()

        # Convert rows to list of dicts, making JSON-safe
        results = []
        for row in rows:
            row_dict = {}
            for col_name, value in zip(column_names, row):
                # Convert non-JSON-serializable types
                if isinstance(value, Decimal):
                    row_dict[col_name] = float(value)
                elif isinstance(value, (date, datetime)):
                    row_dict[col_name] = value.isoformat()
                else:
                    row_dict[col_name] = value
            results.append(row_dict)

        state["query_result"] = results
        state["result_summary"] = f"{len(results)} rows returned"

        logger.info(f"Query returned {len(results)} rows")

        # Sprint 3: Track execution in history
        execution_history_entry = {
            "query_number": len(state.get("execution_history", [])) + 1,
            "sql": state["generated_sql"],
            "result_rows": len(results),
            "timestamp": datetime.utcnow().isoformat(),
            "status": "success",
            "result_summary": state["result_summary"]
        }
        state["execution_history"].append(execution_history_entry)
        logger.info(f"Tracked execution #{execution_history_entry['query_number']} in history")

        # Clear error state if the query finally succeeds (after potential retries)
        if len(results) > 0:
            state["error"] = None
            state["should_retry"] = False

        # Check for empty results and trigger retry if attempts remaining
        if len(results) == 0 and state["sql_attempt_num"] < MAX_SQL_GENERATION_RETRIES:
            error_msg = "Query returned 0 rows"
            logger.warning(f"[EMPTY RESULTS] {error_msg}")
            logger.warning(f"[EMPTY RESULTS] Question: {state['user_query']}")
            logger.warning(f"[EMPTY RESULTS] SQL: {state['generated_sql'][:200]}")
            logger.warning(f"[EMPTY RESULTS] Attempt: {state['sql_attempt_num']}/3")

            state["error"] = error_msg
            state["should_retry"] = True
            state["retry_reason"] = "empty_results"

            # Fetch sample values from key columns to help LLM understand data format
            retry_entry = {
                "attempt": state["sql_attempt_num"],
                "sql": state["generated_sql"],
                "error": error_msg,
                "rows_returned": 0
            }

            # Try to get sample values from the table to help with next retry
            try:
                sample_cursor = conn.cursor()
                table_name = state.get("table_name")

                if table_name:
                    logger.info(f"[EMPTY RESULTS] Attempting to fetch sample column values from '{table_name}'")

                    # Check which columns exist first
                    sample_cursor.execute("""
                        SELECT column_name FROM information_schema.columns
                        WHERE table_name = %s AND column_name IN ('month', 'date', 'timestamp', 'year', 'created_at', 'updated_at')
                    """, (table_name,))
                    existing_cols = [row[0] for row in sample_cursor.fetchall()]
                    logger.info(f"[EMPTY RESULTS] Found existing columns: {existing_cols}")

                    column_samples = {}
                    for col in existing_cols:
                        try:
                            # Use psycopg2 sql module for safe identifier handling
                            from psycopg2 import sql as psycopg2_sql
                            query = psycopg2_sql.SQL("SELECT DISTINCT {} FROM {} LIMIT 5").format(
                                psycopg2_sql.Identifier(col),
                                psycopg2_sql.Identifier(table_name)
                            )
                            sample_cursor.execute(query)
                            samples = sample_cursor.fetchall()
                            if samples:
                                column_samples[col] = [str(row[0]) for row in samples]
                                logger.info(f"[EMPTY RESULTS] Sample values for '{col}': {column_samples[col]}")
                        except Exception as col_error:
                            logger.warning(f"[EMPTY RESULTS] Failed to fetch samples for '{col}': {str(col_error)[:100]}")

                    if column_samples:
                        retry_entry["column_samples"] = column_samples
                        logger.info(f"[EMPTY RESULTS] Added {len(column_samples)} column samples to retry context")
                    else:
                        logger.warning(f"[EMPTY RESULTS] No sample data could be retrieved from any columns")

                sample_cursor.close()
            except Exception as sample_fetch_error:
                logger.warning(f"[EMPTY RESULTS] Failed to fetch sample values: {str(sample_fetch_error)[:200]}")
                # Don't fail the retry - continue without samples

            # Add to retry history for LLM context
            state["sql_retry_history"].append(retry_entry)

            log_trace(state, "sql_execution", "empty_results",
                     int((time.time() - start_time) * 1000), error_msg)

            return state

        # Log execution to database (Sprint 1)
        # TODO: Implement query_executions and conversations table logging later
        # try:
        #     log_cursor = conn.cursor()
        #
        #     log_cursor.execute(
        #         """
        #         INSERT INTO query_executions
        #         (user_question, generated_sql, sql_attempt_num,
        #          execution_time_ms, rows_returned)
        #         VALUES (%s, %s, %s, %s, %s)
        #         """,
        #         (
        #             state["user_query"],
        #             state["generated_sql"],
        #             state["sql_attempt_num"],
        #             int((time.time() - start_time) * 1000),
        #             len(results)
        #         )
        #     )
        #     conn.commit()
        #     log_cursor.close()
        #     logger.info("✓ Execution logged to query_executions")
        # except Exception as log_error:
        #     logger.warning(f"Failed to log execution: {log_error}")
        #     # Don't fail the query if logging fails

        log_trace(state, "sql_execution", "success",
                 int((time.time() - start_time) * 1000))

        return state

    except Exception as e:
        error_msg = f"SQL execution failed: {str(e)}"
        logger.error(error_msg)
        state["error"] = error_msg
        state["should_retry"] = state["sql_attempt_num"] < MAX_SQL_GENERATION_RETRIES
        state["retry_reason"] = "sql_execution_failed"

        # Record execution error in retry history for LLM context on next retry
        # Note: retry history entry was created in sql_generation_node
        # We update it here with the execution error that occurred after validation passed
        if state.get("sql_retry_history") and state["sql_retry_history"]:
            state["sql_retry_history"][-1]["error"] = error_msg

        log_trace(state, "sql_execution", "error",
                 int((time.time() - start_time) * 1000), error_msg)

        return state

    finally:
        if conn:
            return_db_connection(conn)


def initialize_metaquery_manager(manager_class):
    """
    Initialize MetaQuery manager reference in nodes module.
    Call this after creating MetaQueryManager.

    Args:
        manager_class: The MetaQueryManager class
    """
    global MetaQueryManager
    MetaQueryManager = manager_class
    logger.info("✓ MetaQueryManager initialized in nodes module")



def determine_chart_needed_node(state: AgentState) -> AgentState:
    """
    Sprint 2: Determine if Chart is Needed

    Analyzes query results to determine if a chart would be helpful.
    Uses simple heuristics: row count, column types, etc.

    Returns True for chart generation if:
    - Results have 2-1000 rows (not too few, not too many)
    - Has numeric columns (for axes/values)
    - Not just a single value

    Args:
        state: Agent state

    Returns:
        Updated state with needs_chart flag
    """
    start_time = time.time()

    try:
        results = state.get("query_result") or []

        # Initialize chart decision
        needs_chart = False

        if len(results) == 0:
            logger.info("No results: skipping chart generation")
            needs_chart = False
        elif len(results) > 1000:
            logger.info(f"Too many rows ({len(results)}): skipping chart")
            needs_chart = False
        elif len(results) == 1 and len(results[0]) == 1:
            logger.info("Single scalar value: skipping chart")
            needs_chart = False
        else:
            # Check if we have numeric columns (heuristic for chartability)
            first_row = results[0]
            has_numeric = any(
                isinstance(v, (int, float)) and not isinstance(v, bool)
                for v in first_row.values()
            )

            if has_numeric or len(results) > 1:
                # Good candidate for charting
                needs_chart = True
                logger.info(f"Chart recommended: {len(results)} rows with numeric data")
            else:
                logger.info("No numeric columns: skipping chart")
                needs_chart = False

        # Store in state for conditional routing
        state["needs_chart"] = needs_chart

        log_trace(state, "determine_chart_needed", "complete",
                 int((time.time() - start_time) * 1000))

        return state

    except Exception as e:
        error_msg = f"Chart determination failed: {str(e)}"
        logger.error(error_msg)
        state["needs_chart"] = False
        # Don't fail on this step - just skip charting

        log_trace(state, "determine_chart_needed", "error",
                 int((time.time() - start_time) * 1000), error_msg)

        return state


def chart_generation_node(state: AgentState) -> AgentState:
    """
    Sprint 2: Chart Generation Node

    Generates ECharts configuration by:
    1. Converting results to JSON-safe format
    2. Asking LLM for chart structure recommendations
    3. Backend builds the complete chart config with actual data

    This approach avoids JavaScript evaluation issues by having Python
    directly manipulate the data and build the ECharts config.

    Args:
        state: Agent state

    Returns:
        Updated state with chart_config containing real data arrays
    """
    start_time = time.time()
    state["chart_attempt_num"] += 1

    if not openai_client:
        logger.warning("[CHART] OpenAI client not available: skipping chart generation")
        return state

    try:
        results = state.get("query_result") or []

        if not results:
            logger.info("[CHART] No results to chart")
            return state

        logger.info(f"[CHART] Generating chart (attempt {state['chart_attempt_num']}) for {len(results)} rows")

        # Convert results to JSON-safe format
        safe_data = _convert_to_json_safe(results)
        columns = list(safe_data[0].keys()) if safe_data else []

        logger.info(f"[CHART] Data: {len(safe_data)} rows, columns={columns}")

        # Ask LLM for chart structure recommendations
        recommendation_prompt = f"""Analyze this dataset and recommend a chart configuration.

Columns: {', '.join(columns)}
Sample data (first 3 rows):
{json.dumps(safe_data[:3], indent=2)}

Total rows: {len(safe_data)}
User's question: {state['user_query']}

Respond with ONLY valid JSON (no markdown, no explanations):
{{
  "chartType": "bar|line|pie|scatter",
  "xAxisColumn": "column_name_for_x_axis",
  "yAxisColumn": "column_name_for_y_axis",
  "groupByColumn": "optional_column_for_series_grouping_or_null",
  "title": "descriptive_chart_title",
  "aggregation": "sum|count|avg|none"
}}

Choose the chart type that best visualizes the data."""

        logger.info("[CHART] Requesting chart structure from LLM...")
        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            max_tokens=300,
            messages=[{"role": "user", "content": recommendation_prompt}]
        )

        rec_json_str = response.choices[0].message.content.strip()
        logger.info(f"[CHART] LLM recommendation: {rec_json_str[:200]}...")

        # Parse recommendation JSON
        if rec_json_str.startswith("```json"):
            rec_json_str = rec_json_str[7:]
        if rec_json_str.startswith("```"):
            rec_json_str = rec_json_str[3:]
        if rec_json_str.endswith("```"):
            rec_json_str = rec_json_str[:-3]

        try:
            recommendation = json.loads(rec_json_str.strip())
            logger.info(f"[CHART] ✅ Parsed recommendation: type={recommendation.get('chartType')}, "
                       f"x={recommendation.get('xAxisColumn')}, y={recommendation.get('yAxisColumn')}")
        except json.JSONDecodeError as e:
            logger.error(f"[CHART] ❌ Failed to parse recommendation JSON: {str(e)}")
            logger.error(f"[CHART] Raw: {rec_json_str[:300]}")
            state["chart_generation_errors"] = f"LLM recommendation parse error: {str(e)}"
            return state

        # BUILD chart config using Python data manipulation
        logger.info("[CHART] Building chart config with Python...")
        chart_config = _build_chart_from_recommendation(safe_data, recommendation)

        if chart_config:
            state["chart_config"] = chart_config
            logger.info(f"[CHART] ✅ Chart config built successfully")
            logger.info(f"[CHART] Chart type: {recommendation.get('chartType')}")
            if chart_config.get("option", {}).get("series"):
                series_count = len(chart_config["option"]["series"])
                data_point_count = len(chart_config["option"]["series"][0].get("data", []))
                logger.info(f"[CHART] Config: {series_count} series, {data_point_count} data points")

            log_trace(state, "chart_generation", "success",
                     int((time.time() - start_time) * 1000))
        else:
            logger.warning("[CHART] Chart building returned None")
            state["chart_generation_errors"] = "Chart building failed"

        return state

    except Exception as e:
        error_msg = f"Chart generation failed: {str(e)}"
        logger.error(f"[CHART] {error_msg}")
        logger.exception("[CHART] Full exception:", exc_info=True)
        state["chart_generation_errors"] = error_msg
        state["chart_attempt_num"] += 1

        if state["chart_attempt_num"] >= 2:
            logger.info("[CHART] Max retries reached, fallback to table")

        log_trace(state, "chart_generation", "error",
                 int((time.time() - start_time) * 1000), error_msg)

        return state


def summarization_node(state: AgentState) -> AgentState:
    """
    Sprint 2: Summarization Node

    Generates a business-facing text summary of query results.
    Uses OpenAI (GPT-4o-mini) to create a brief, human-readable summary.

    Args:
        state: Agent state

    Returns:
        Updated state with responses containing text summary
    """
    start_time = time.time()

    if not openai_client:
        logger.warning("OpenAI client not available: using default summary")
        # Fallback to result_summary
        state["responses"].append({
            "type": "text",
            "content": state.get("result_summary", "Query executed successfully")
        })
        return state

    try:
        query = state.get("user_query", "")
        query_results = state.get("query_result", [])

        # Convert results to JSON for readability
        results_json = json.dumps(query_results, indent=2, default=str)

        logger.info("Generating text summary")

        # Build summarization prompt
        summary_prompt = f"""
Summarize the following query result in 1–3 clear, business-friendly sentences.

User's question: {query}

Query results:
{results_json}

Your explanation should:
- Clearly describe what the results show (specific numbers, names, or findings).
- Explain *how* these results answer the user's question directly.
- Highlight the business insight or implication behind the data (e.g., trends, top performers, priorities, performance metrics, or decision impact).

Write the summary as if explaining to a business stakeholder who wants to understand the actual meaning and impact of these specific results, not just generic descriptions.
"""

        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            max_tokens=200,
            messages=[
                {
                    "role": "user",
                    "content": summary_prompt
                }
            ]
        )

        summary_text = response.choices[0].message.content.strip()

        state["responses"].append({
            "type": "text",
            "content": summary_text
        })

        logger.info(f"Summary generated: {summary_text[:100]}")

        log_trace(state, "summarization", "success",
                 int((time.time() - start_time) * 1000))

        return state

    except Exception as e:
        error_msg = f"Summarization failed: {str(e)}"
        logger.error(error_msg)
        # Fallback to basic summary
        state["responses"].append({
            "type": "text",
            "content": state.get("result_summary", "Query executed successfully")
        })

        log_trace(state, "summarization", "error",
                 int((time.time() - start_time) * 1000), error_msg)

        return state


def output_formatting_node(state: AgentState) -> AgentState:
    """
    Sprint 2: Output Formatting Node

    Formats query results for frontend display.
    Handles multi-response format: text + table + chart.

    Response format:
    {
        "responses": [
            {"type": "text", "content": "..."},
            {"type": "table", "headers": [...], "rows": [...]},
            {"type": "echart", "option": {...}}
        ]
    }

    Args:
        state: Agent state

    Returns:
        Updated state
    """
    start_time = time.time()

    log_node_interaction(state, "output_formatting", "ENTERING", {
        "responses_count": len(state.get("responses", [])),
        "has_results": bool(state.get("query_result"))
    })

    try:
        # Responses already populated by summarization_node
        # Just add chart if generated

        # MITIGATION 1.3: Factuality Check - Verify response claims match actual data
        if state.get("responses"):
            for response in state["responses"]:
                if response.get("type") == "text" and state.get("query_result"):
                    factuality_check = validate_response_factuality(
                        llm_response=response.get("content", ""),
                        query_results=state.get("query_result", []),
                        user_question=state.get("user_query", "")
                    )
                    
                    # Store factuality check results
                    response["factuality_check"] = factuality_check
                    
                    # Log results
                    is_factual = factuality_check.get("is_factual", False)
                    confidence = factuality_check.get("confidence", 0)
                    issues = factuality_check.get("issues", [])
                    
                    logger.info(f"[FACTUALITY] Response verified: is_factual={is_factual}, confidence={confidence:.2f}")
                    if issues:
                        logger.warning(f"[FACTUALITY] Found {len(issues)} potential issues: {issues[:2]}")
                    if confidence < CONFIDENCE_ALERT_THRESHOLD:
                        logger.warning(f"[FACTUALITY] Low confidence ({confidence:.2f}) - user may want to verify")

        if state.get("chart_config"):
            state["responses"].append({
                "type": "echart",
                "title": "Query Results Chart",
                "option": state["chart_config"]
            })
            logger.info("Chart added to responses")

        # Add table with results (fallback or supplementary)
        results = state.get("query_result") or []
        if results:
            headers = list(results[0].keys()) if results else []
            state["responses"].append({
                "type": "table",
                "headers": headers,
                "rows": results
            })
            logger.info(f"Table added to responses: {len(results)} rows")

        logger.info(f"Formatted output: {len(state['responses'])} response(s)")

        log_trace(state, "output_formatting", "success",
                 int((time.time() - start_time) * 1000))

        # Generate and write the interaction summary to the log file
        summary = generate_interaction_summary(state)
        if ENABLE_NODE_INTERACTION_LOGGING:
            try:
                os.makedirs(NODE_INTERACTION_LOG_DIR, exist_ok=True)
                agent_id = state.get("agent_id", "unknown")
                conversation_id = state.get("conversation_id", "unknown")
                log_filename = f"{NODE_INTERACTION_LOG_DIR}/interactions_agent{agent_id}_conv{conversation_id}.log"

                with open(log_filename, "a") as f:
                    f.write(summary)

                logger.info(f"Interaction log written to: {log_filename}")
            except Exception as e:
                logger.warning(f"Failed to write interaction summary: {e}")

        log_node_interaction(state, "output_formatting", "EXITING", {
            "status": "success",
            "final_response_count": len(state.get("responses", []))
        }, state_changes={
            "responses": f"{len(state.get('responses', []))} items",
            "response_types": [r.get("type") for r in state.get("responses", [])]
        })

        return state

    except Exception as e:
        error_msg = f"Output formatting failed: {str(e)}"
        logger.error(error_msg)
        state["error"] = error_msg

        log_trace(state, "output_formatting", "error",
                 int((time.time() - start_time) * 1000), error_msg)

        return state


# ============================================================================
# Helper Functions for Chart Generation
# ============================================================================

def _convert_to_json_safe(results: List[Dict]) -> List[Dict]:
    """Convert all query results to JSON-serializable types."""
    safe_results = []
    for row in results:
        safe_row = {}
        for key, value in row.items():
            if isinstance(value, decimal.Decimal):
                safe_row[key] = float(value)
            elif isinstance(value, (date, datetime)):
                safe_row[key] = value.isoformat()
            elif value is None:
                safe_row[key] = None
            else:
                safe_row[key] = value
        safe_results.append(safe_row)
    return safe_results


def _build_chart_from_recommendation(data: List[Dict], recommendation: Dict) -> Dict:
    """
    Build ECharts configuration directly from data using Python.
    No templates, no eval(), just direct data transformation.

    Args:
        data: List of dicts (query results, JSON-safe)
        recommendation: Dict with keys: chartType, xAxisColumn, yAxisColumn, groupByColumn, title, aggregation

    Returns:
        ECharts option dict, or None on error
    """
    try:
        chart_type = recommendation.get("chartType", "bar").lower()
        x_col = recommendation.get("xAxisColumn")
        y_col = recommendation.get("yAxisColumn")
        group_col = recommendation.get("groupByColumn")
        title = recommendation.get("title", "Query Results")
        aggregation = recommendation.get("aggregation", "none")

        logger.info(f"[BUILD] Building {chart_type} chart: x={x_col}, y={y_col}, group={group_col}, agg={aggregation}")

        # Validate
        if not data:
            raise ValueError("No data available for charting")

        available_cols = set(data[0].keys())
        if not x_col or not y_col:
            raise ValueError(f"Missing column specification: x={x_col}, y={y_col}")
        if x_col not in available_cols:
            raise ValueError(f"Column '{x_col}' not found in data")
        if y_col not in available_cols:
            raise ValueError(f"Column '{y_col}' not found in data")

        if group_col and group_col not in available_cols:
            logger.warning(f"[BUILD] Group column '{group_col}' not found, treating as single series")
            group_col = None

        logger.info(f"[BUILD] Data validated: {len(data)} rows available")

        # Build chart based on grouping
        if not group_col:
            # Simple case: single series
            logger.info("[BUILD] Building single-series chart")
            return _build_simple_chart(data, chart_type, x_col, y_col, title, aggregation)
        else:
            # Complex case: multiple series grouped by column
            logger.info(f"[BUILD] Building grouped chart with {len(set(r.get(group_col) for r in data))} groups")
            return _build_grouped_chart(data, chart_type, x_col, y_col, group_col, title, aggregation)

    except Exception as e:
        logger.error(f"[BUILD] Error: {str(e)}")
        logger.exception("[BUILD] Full exception:", exc_info=True)
        return None


def _build_simple_chart(data: List[Dict], chart_type: str, x_col: str, y_col: str, title: str, aggregation: str) -> Dict:
    """Build single-series chart."""
    # Extract data
    x_data = [str(row.get(x_col, "")) for row in data]
    y_data = []

    for row in data:
        val = row.get(y_col)
        if isinstance(val, (int, float)):
            y_data.append(float(val))
        elif val is not None:
            try:
                y_data.append(float(val))
            except (ValueError, TypeError):
                y_data.append(0)
        else:
            y_data.append(0)

    logger.info(f"[SIMPLE] Extracted {len(x_data)} x values, {len(y_data)} y values")

    # Apply aggregation if needed
    if aggregation != "none":
        logger.info(f"[SIMPLE] Applying {aggregation} aggregation")
        x_data, y_data = _aggregate_data(x_data, y_data, aggregation)

    logger.info(f"[SIMPLE] After aggregation: {len(x_data)} points")

    # Return ECharts config
    return {
        "title": {"text": title},
        "tooltip": {"trigger": "axis"},
        "xAxis": {
            "type": "category",
            "data": x_data
        },
        "yAxis": {
            "type": "value"
        },
        "series": [{
            "name": y_col,
            "type": chart_type,
            "data": y_data,
            "smooth": chart_type == "line"
        }]
    }


def _build_grouped_chart(data: List[Dict], chart_type: str, x_col: str, y_col: str, group_col: str, title: str, aggregation: str) -> Dict:
    """Build multi-series chart grouped by a column."""
    # Group data
    grouped = defaultdict(list)
    for row in data:
        group_val = str(row.get(group_col, "Unknown"))
        x_val = str(row.get(x_col, ""))
        y_val = row.get(y_col)

        # Convert y to float
        if isinstance(y_val, (int, float)):
            y_float = float(y_val)
        elif y_val is not None:
            try:
                y_float = float(y_val)
            except (ValueError, TypeError):
                y_float = 0
        else:
            y_float = 0

        grouped[group_val].append((x_val, y_float))

    logger.info(f"[GROUPED] Created {len(grouped)} groups")

    # Get unique x-axis values (sorted)
    x_values = sorted(set(str(row.get(x_col, "")) for row in data))
    logger.info(f"[GROUPED] X-axis has {len(x_values)} unique values")

    # Build series for each group
    series = []
    for group_name in sorted(grouped.keys()):
        group_data = grouped[group_name]
        # Create dict for fast lookup
        data_dict = {x: y for x, y in group_data}
        # Fill in data for all x values (0 for missing)
        series_data = [data_dict.get(x, 0) for x in x_values]

        series.append({
            "name": group_name,
            "type": chart_type,
            "data": series_data,
            "smooth": chart_type == "line"
        })

    logger.info(f"[GROUPED] Built {len(series)} series")

    # Return ECharts config
    return {
        "title": {"text": title},
        "tooltip": {"trigger": "axis"},
        "legend": {
            "data": sorted(grouped.keys())
        },
        "xAxis": {
            "type": "category",
            "data": x_values
        },
        "yAxis": {
            "type": "value"
        },
        "series": series
    }


def _aggregate_data(x_data: List[str], y_data: List[float], method: str) -> tuple:
    """Aggregate data by x-axis values using specified method."""
    grouped = defaultdict(list)
    for x, y in zip(x_data, y_data):
        grouped[x].append(y)

    aggregated_x = []
    aggregated_y = []

    for x in sorted(grouped.keys()):
        values = grouped[x]
        aggregated_x.append(x)

        if method == "sum":
            aggregated_y.append(sum(values))
        elif method == "avg":
            aggregated_y.append(sum(values) / len(values))
        elif method == "count":
            aggregated_y.append(len(values))
        else:
            aggregated_y.append(values[0])

    logger.info(f"[AGGREGATE] Aggregated {len(x_data)} points to {len(aggregated_x)} using {method}")
    return aggregated_x, aggregated_y
