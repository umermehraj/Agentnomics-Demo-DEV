"""
Query Planning Prompts
LLM prompts for query planning and result verification
"""

PROMPT_QUERY_PLANNING_INITIAL = """You are a SQL query planning expert. Analyze the user's question and determine the best strategy for answering it.

User Question: {user_query}

Available Tables and Columns:
{table_schema}

Based on the question, decide whether this should be answered with:
1. SIMPLE: A single SQL query that directly answers the question
2. MULTI: Multiple sequential SQL queries (e.g., first get aggregate, then drill down; or first check one table, then join with another)

Provide your response in the following JSON format:
{{
    "mode": "simple" or "multi",
    "reasoning": "Brief explanation of why you chose this mode",
    "estimated_steps": 1 or 2+,
    "plan_summary": "High-level description of the approach"
}}

Remember:
- Choose SIMPLE if the answer can be retrieved in one query
- Choose MULTI if you need to iteratively refine or build upon previous results
- Consider complexity, data size, and the need for intermediate filtering"""


PROMPT_SQL_GENERATION_SIMPLE = """Generate a single SQL query to answer the user's question.

User Question: {user_query}

Available Tables and Columns:
{table_schema}

Previous conversation context:
{chat_history}

Generate a single, optimized SQL query that directly answers the question. Ensure it:
- Returns all relevant columns needed to answer the question
- Uses appropriate WHERE clauses for filtering
- Uses GROUP BY and aggregation when needed
- Is efficient and readable

Return ONLY the SQL query (no markdown, no explanation)."""


PROMPT_SQL_GENERATION_MULTI_FIRST = """Generate the FIRST SQL query in a multi-step analysis to answer the user's question.

User Question: {user_query}

Available Tables and Columns:
{table_schema}

Execution Plan:
{execution_plan}

This is the first query in a multi-query sequence. Generate a query that:
- Retrieves initial data to understand the question scope
- May aggregate or filter to set up for follow-up queries
- Returns columns that will be useful for verification and follow-up analysis

Return ONLY the SQL query (no markdown, no explanation)."""


PROMPT_RESULT_VERIFICATION = """Analyze whether the query results fully answer the user's original question.

User Question: {user_query}

Current Query Results (first 10 rows):
{query_results}

Execution History (previous queries executed):
{execution_history}

Review the results against the original question. Determine if:
1. The results fully answer the question (status: "complete")
2. Additional queries are needed for a complete answer (status: "incomplete")
3. The results need clarification or are ambiguous (status: "ambiguous")

Provide your response in JSON format:
{{
    "status": "complete" | "incomplete" | "ambiguous",
    "confidence": 0.0 to 1.0,
    "summary": "Summary of what the results show",
    "remaining_questions": "If incomplete, what additional info is needed",
    "next_steps": "Recommended follow-up query or action"
}}

Be conservative: if there's any doubt that the results are incomplete, mark as incomplete."""


PROMPT_SQL_GENERATION_FOLLOWUP = """Generate a follow-up SQL query based on the verification assessment.

User Question: {user_query}

Available Tables and Columns:
{table_schema}

Previous Results:
{previous_results}

Verification Assessment:
{verification_assessment}

Generate the next SQL query that addresses the identified gaps. This query should:
- Build on the previous results
- Answer the remaining questions identified in the verification
- Return data that completes the answer to the original question

Return ONLY the SQL query (no markdown, no explanation)."""
