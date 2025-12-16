"""
OpenAI Chat LLM Wrapper for SQL Generation
"""

import logging
import os
from typing import Optional
from openai import OpenAI

logger = logging.getLogger(__name__)


class OpenAIChat:
    """Wrapper around OpenAI Chat API for SQL generation."""

    def __init__(self, config: Optional[dict] = None):
        """
        Initialize OpenAI Chat wrapper.

        Args:
            config: Configuration dict with:
                - openai_api_key: OpenAI API key
                - model: Model name (default: gpt-4o-mini)
                - temperature: Temperature (default: 0.0)
                - max_tokens: Max tokens (default: 4096)
                - n_results_ddl: Number of DDL results to retrieve (default: 3)
        """
        self.config = config or {}

        # Get API key from config or environment
        api_key = self.config.get("openai_api_key") or os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("OpenAI API key not found in config or environment")

        self.client = OpenAI(api_key=api_key)
        self.model = self.config.get("model", "gpt-4o-mini")
        self.temperature = self.config.get("temperature", 0.0)
        self.max_tokens = self.config.get("max_tokens", 4096)
        self.n_results_ddl = self.config.get("n_results_ddl", 3)

        logger.info(f"✓ OpenAI Chat initialized: model={self.model}, temperature={self.temperature}")

    def generate_sql(self, question: str, ddl_context: str = "", retry_context: Optional[list] = None,
                    execution_plan: Optional[dict] = None, generation_mode: str = "simple",
                    mode_context: Optional[dict] = None, column_samples: Optional[dict] = None,
                    sample_rows: Optional[list] = None) -> str:
        """
        Generate SQL from natural language question.
        Supports intelligent retry with context from previous failed attempts.
        Sprint 3: Supports multi-mode SQL generation (simple, multi_first, followup).

        Args:
            question: User's natural language question
            ddl_context: DDL schema context to use for generation
            retry_context: Optional list of previous failed attempts with their errors.
                          Format: [{attempt: int, sql: str, error: str}, ...]
                          When provided, enhances system prompt and user message with error context.
            execution_plan: Optional execution plan from query planning (Sprint 3)
            generation_mode: "simple" (default), "multi_first", or "followup" (Sprint 3)
            mode_context: Additional context for the mode (plan, assessment, etc.)
            column_samples: Optional dict of sample values per column {col_name: [val1, val2, ...]}
            sample_rows: Optional list of actual data rows [{col: val, ...}, ...]

        Returns:
            Generated SQL query string

        Raises:
            Exception: If API call fails
        """
        logger.info(f"Generating SQL for question: {question[:100]} (mode: {generation_mode})")

        # DEBUG: Log what schema context we're using
        if ddl_context:
            logger.info(f"[SQL_GEN_DEBUG] DDL Context provided ({len(ddl_context)} chars):")
            logger.info(f"[SQL_GEN_DEBUG] {ddl_context[:500]}")
        else:
            logger.warning(f"[SQL_GEN_DEBUG] NO DDL CONTEXT PROVIDED - LLM will generate SQL without schema!")

        # Sprint 3: Add mode-specific context to the question
        mode_hint = ""
        if generation_mode == "multi_first" and mode_context:
            plan = mode_context.get("plan", {})
            mode_hint = f"\nNOTE: This is the FIRST query in a multi-query sequence. Plan: {plan.get('plan_summary', 'Analyze question')}"
            logger.info("[SQL_GEN] Mode: MULTI_FIRST - generating first query in sequence")
        elif generation_mode == "followup" and mode_context:
            assessment = mode_context.get("assessment", {}) or {}
            previous = mode_context.get("previous_results") or {}
            mode_hint = f"\nNOTE: This is a FOLLOW-UP query based on previous results. Previous query returned {previous.get('result_rows', '?')} rows. Assessment: {assessment.get('remaining_questions', 'Need additional analysis')}"
            logger.info("[SQL_GEN] Mode: FOLLOWUP - generating follow-up query")
        else:
            logger.info("[SQL_GEN] Mode: SIMPLE - generating single query")

        # Build system prompt - enhance for retries
        if retry_context:
            system_prompt = """You are a SQL generation expert. Generate valid PostgreSQL queries based on user questions.
Only use the provided schema context. Never make up tables or columns.
Return ONLY the SQL query, nothing else. No explanations, no markdown, just the SQL.

CRITICAL: Previous attempts have failed. Analyze the errors carefully and avoid repeating the same mistakes:
- Review the error messages from previous attempts
- Check the ACTUAL DATA SAMPLES shown in the user message - these show the real data format in the database
- Use the correct format shown in the examples
- Consider what went wrong (syntax errors, missing columns, wrong data formats, wrong table names, etc.)
- Adjust your SQL accordingly to fix the identified issues"""
        else:
            system_prompt = """You are a SQL generation expert. Generate valid PostgreSQL queries based on user questions.
Only use the provided schema context. Never make up tables or columns.
Return ONLY the SQL query, nothing else. No explanations, no markdown, just the SQL."""

        # Build user message with retry context if available
        if retry_context:
            # Format previous attempts for LLM
            retry_history = "Previous attempts and their errors:\n"
            sample_data_hints = ""

            for attempt in retry_context:
                attempt_num = attempt.get("attempt", "?")
                sql = attempt.get("sql", "N/A")
                error = attempt.get("error", "No error recorded")
                retry_history += f"\nAttempt {attempt_num}:\n"
                if sql:
                    retry_history += f"  SQL: {sql}\n"
                retry_history += f"  Error: {error}\n"

                # Extract and format sample data if available
                column_samples = attempt.get("column_samples", {})
                if column_samples:
                    if not sample_data_hints:
                        sample_data_hints = "\nACTUAL DATA SAMPLES from the table (use these as reference for data format):\n"
                    for col_name, sample_values in column_samples.items():
                        formatted_samples = ", ".join(f"'{v}'" for v in sample_values[:5])
                        sample_data_hints += f"  • {col_name}: {formatted_samples}\n"
                        logger.info(f"[RETRY] Added sample data for column '{col_name}': {formatted_samples}")

            user_message = f"""Schema:
{ddl_context}

{retry_history}{sample_data_hints}

IMPORTANT: Look at the actual data samples above. Use the correct date/time/format patterns shown in the examples.

Current Question: {question}{mode_hint}

Based on the errors from previous attempts and the actual data samples shown above, generate a corrected SELECT query."""

            logger.info(f"[RETRY] Including {len(retry_context)} previous attempts with sample data in retry prompt")
        else:
            # Build standard user message with sample data if available
            if ddl_context:
                # Format sample data for prompt
                sample_data_context = ""
                if column_samples:
                    sample_data_context += "\nColumn Data Samples:\n"
                    for col_name, values in column_samples.items():
                        formatted_values = []
                        for v in values:
                            if isinstance(v, str):
                                formatted_values.append(f"'{v}'")
                            else:
                                formatted_values.append(str(v))
                        sample_data_context += f"  • {col_name}: {', '.join(formatted_values)}\n"
                    logger.info(f"[SQL_GEN] Added {len(column_samples)} column samples to prompt")

                # Format sample rows for prompt
                if sample_rows:
                    sample_data_context += "\nSample Data (First Rows):\n"
                    rows_to_show = sample_rows[:5]  # Show first 5 rows in prompt
                    if rows_to_show:
                        columns = list(rows_to_show[0].keys())
                        sample_data_context += "| " + " | ".join(columns[:5]) + " |\n"  # Limit columns shown
                        sample_data_context += "|" + "|".join(["---"] * min(5, len(columns))) + "|\n"
                        for row in rows_to_show:
                            values = []
                            for col in columns[:5]:
                                val = row.get(col, "NULL")
                                if isinstance(val, str) and len(val) > 20:
                                    val = val[:17] + "..."
                                values.append(str(val))
                            sample_data_context += "| " + " | ".join(values) + " |\n"
                    logger.info(f"[SQL_GEN] Added {len(rows_to_show)} sample rows to prompt")

                user_message = f"""Schema:
{ddl_context}{sample_data_context}

Question: {question}{mode_hint}

Generate a SELECT query to answer the question."""
            else:
                logger.warning("[SQL_GEN_DEBUG] Generating SQL without any schema context!")
                user_message = f"Generate a SELECT query for: {question}{mode_hint}"

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_message}
                ],
                temperature=self.temperature,
                max_tokens=self.max_tokens,
            )

            sql = response.choices[0].message.content.strip()
            logger.info(f"Generated SQL: {sql[:200]}")
            return sql

        except Exception as e:
            logger.error(f"OpenAI API error: {e}")
            raise
