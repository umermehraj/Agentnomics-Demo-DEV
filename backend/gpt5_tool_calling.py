# gpt5_tool_calling.py

from normalizer import normalize_to_standard_messages
from flask import request, jsonify, Blueprint, current_app
from flask_cors import cross_origin
from openai import OpenAI
import os
import json
import pandas as pd
import difflib
import re
from decimal import Decimal
from datetime import datetime, date

# Import pgvector for vector retrieval
try:
    from pgvector_store import get_db_connection, search_documents
    PGVECTOR_AVAILABLE = True
except ImportError:
    PGVECTOR_AVAILABLE = False
    print("Warning: pgvector_store not available, using filesystem fallback")

# Phase 1 models for table resolution
try:
    from models_phase1 import AgentReport, Agent, Report
except Exception:
    AgentReport = None
    Agent = None
    Report = None

# SQL ingestion metadata (optional)
try:
    from models_sql import UploadedFile
except Exception:
    UploadedFile = None


user_query_bp = Blueprint("user_query", __name__)
client = OpenAI()
MAX_HISTORY_MESSAGES = 12
MAX_HISTORY_CHARS = 1200

# def handle_model_or_tool_output(raw_result):
#     try:
#         normalized = normalize_to_standard_messages(raw_result)
#         return {
#             "ok": True,
#             "message": normalized  # frontend should always read `message.response_type`
#         }
#     except Exception as e:
#         return {
#             "ok": False,
#             "message": {"response_type": "error", "content": f"Normalization failed: {e}"}
#         }
    
# ------------------ QORVO SPECIFIC ------------------ #
def _project_root():
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.dirname(here)  # backend/ -> project root

def _reports_dir():
    return os.path.join(_project_root(), "frontend", "public", "reports")

def load_qorvo_df(name: str) -> pd.DataFrame:
    """
    name in {"rebate_agreement", "pricing_agreement", "quotes_part", "quotes", "comissions", "zpl"}.
    """
    files = {
        "rebate_agreement": "rebate_agreement.csv",
        "pricing_agreement": "pricing_agreement.csv",
        "quotes_part": "quotes_part.csv"
    }
    path = os.path.join(_reports_dir(), files[name])
    return pd.read_csv(path)

# ------------------ UTILITIES ------------------ #

# In-memory cache for CSV dataframes (keyed by agent_id)
_CSV_CACHE = {}

def _json_safe(value):
    """Convert common non-JSON types to serializable equivalents."""
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _resolve_table_name_from_payload(data: dict, agent_id: int | None) -> str | None:
    """
    Resolve a db table name using any available hints:
    - Explicit table_name/db_table_name
    - report_id -> Report.db_table_name
    - dataset_name -> UploadedFile.db_table_name
    - agent_id -> AgentReport or child reports
    """
    # Explicit hints
    table_name = (data.get("table_name") or data.get("db_table_name") or "").strip()
    if table_name:
        return table_name

    # report_id lookup
    report_id = data.get("report_id")
    if report_id and Report:
        try:
            report_obj = Report.query.get(int(report_id))
            if report_obj and report_obj.db_table_name:
                return report_obj.db_table_name
        except Exception:
            pass

    # dataset_name via UploadedFile
    dataset_name = data.get("dataset_name")
    if dataset_name and UploadedFile:
        try:
            uploaded = UploadedFile.query.filter_by(dataset_name=dataset_name).first()
            if uploaded and uploaded.db_table_name:
                return uploaded.db_table_name
        except Exception:
            pass

    # agent-based resolution
    if agent_id and AgentReport and Agent:
        link = (
            AgentReport.query.filter_by(agent_id=agent_id)
            .order_by(AgentReport.display_order)
            .first()
        )
        if link and link.report and link.report.db_table_name:
            return link.report.db_table_name

        agent_obj = Agent.query.get(agent_id)
        if agent_obj and hasattr(agent_obj, "get_all_child_reports"):
            try:
                for rep in agent_obj.get_all_child_reports():
                    if rep.db_table_name:
                        return rep.db_table_name
            except Exception:
                pass

    return None

def _load_df_for_agent(agent_id: int):
    """
    Load CSV dataframe for given agent_id.
    Uses in-memory cache to avoid re-reading files.

    Args:
        agent_id: Agent ID to load CSV for

    Returns:
        Tuple of (dataframe, error_message)
    """
    try:
        # Check cache first
        if agent_id in _CSV_CACHE:
            print(f"[CSV] Using cached dataframe for agent {agent_id}")
            return _CSV_CACHE[agent_id], None

        # Import models here to avoid circular imports
        from models_phase1 import Agent, AgentReport
        import os

        # Look up agent from database
        agent = Agent.query.get(agent_id)
        if not agent:
            return None, f"Agent {agent_id} not found"

        # Get first report for this agent
        agent_report = AgentReport.query.filter_by(agent_id=agent_id).order_by(AgentReport.display_order).first()
        if not agent_report or not agent_report.report:
            return None, f"No report found for agent {agent_id}"

        report = agent_report.report

        # Fetch CSV from S3
        if not report.s3_key or not report.s3_bucket:
            return None, f"No S3 location configured for report {report.title}"

        from s3_utils import get_file_from_s3
        import io

        result = get_file_from_s3(report.s3_key, report.s3_bucket)

        if not result['success']:
            return None, f"Failed to fetch CSV from S3: {result.get('error')}"

        # Load CSV from bytes
        df = pd.read_csv(io.BytesIO(result['content']))
        print(f"[CSV] Loaded {len(df)} rows from S3: {report.original_filename}")

        # Cache it
        _CSV_CACHE[agent_id] = df

        return df, None

    except Exception as e:
        print(f"[CSV] Error loading dataframe for agent {agent_id}: {e}")
        import traceback
        traceback.print_exc()
        return None, f"Error loading CSV: {str(e)}"

def _load_df_from_current_csv():
    """Legacy function - use _load_df_for_agent() instead"""
    df = getattr(current_app, "CURRENT_DF", None)
    if df is not None:
        return df, None

    # If no dataframe is loaded, return error
    return None, "No CSV data loaded. Please select a report first."

def _normalize(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()

def _guess_column_from_question(question: str, columns: list[str]) -> str | None:
    if not columns:
        return None

    q_norm = _normalize(question)
    norm_headers = [_normalize(c) for c in columns]

    # Match exact 'normalized' question to column
    cutoff = 0.95 if len(q_norm.split()) <= 1 else 0.85
    close = difflib.get_close_matches(q_norm, norm_headers, n=1, cutoff=cutoff)
    if close:
        return columns[norm_headers.index(close[0])]


    # Synonyms for common terms
    tokens = set(q_norm.split())
    synonyms = {
        "available quantity": [
            "available", "availability", "on hand", "onhand", "stock", "inventory", "qty", "quantity"
        ],
        "price": [
            "price", "cost", "usd", "amount", "contract price", "contract", "unit price", "per unit"
        ],
        "lead time": [
            "lead", "leadtime", "days", "lt", "lead-time"
        ],
    }


    scored = []
    for col, col_norm in zip(columns, norm_headers):
        col_tokens = set(col_norm.split())
        score = len(tokens & col_tokens)
        for _, words in synonyms.items():
            if any(w in tokens for w in words) and any(w in col_tokens for w in words):
                score += 2
        if score:
            scored.append((score, col))
    if scored:
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[0][1]

    # Worst case, try to match any token in the question to the column names
    for t in tokens:
        close = difflib.get_close_matches(t, norm_headers, n=1, cutoff=0.8)
        if close:
            return columns[norm_headers.index(close[0])]

    return None

def _retrieve_context_for(question: str, agent_id: int, top_k: int = 5, min_similarity: float = 0.6) -> tuple[str, str]:
    """
    Returns (context_str, prompt_template).
    Uses pgvector for vector search with similarity filtering (Mitigation 1.2).
    
    Prevents ~25% of hallucinations by filtering irrelevant context before LLM sees it.

    Args:
        question: User's query
        agent_id: Agent ID to retrieve context for
        top_k: Number of documents to retrieve per collection
        min_similarity: Minimum similarity threshold (0.0-1.0, default 0.6)

    Returns:
        Tuple of (context_str, prompt_template)
    """
    try:
        # Import models here to avoid circular imports
        from models_phase1 import Agent, AgentReport

        # Look up agent from database
        agent = Agent.query.get(agent_id)
        if not agent:
            print(f"[retrieval] ❌ Agent {agent_id} not found")
            return "", ""

        # Get system prompt from agent
        prompt_tmpl = agent.system_prompt or ""

        if not PGVECTOR_AVAILABLE:
            print("[pgvector] pgvector not available")
            return "", prompt_tmpl

        # Get collection names from agent's reports
        agent_reports = AgentReport.query.filter_by(agent_id=agent_id).order_by(AgentReport.display_order).all()
        collection_names = []

        for ar in agent_reports:
            if ar.report and ar.report.vector_collection_name:
                collection_names.append(ar.report.vector_collection_name)
                print(f"[pgvector] Found collection: {ar.report.vector_collection_name}")

        if not collection_names:
            print(f"[pgvector] ⚠ No vector collections found for agent {agent_id}")
            return "", prompt_tmpl

        # Search pgvector
        conn = get_db_connection()
        all_results = []

        for collection_name in collection_names:
            try:
                results = search_documents(
                    conn,
                    query=question,
                    collection_name=collection_name,
                    limit=top_k * 2  # Fetch more to account for filtering
                )
                all_results.extend(results)
                print(f"[pgvector] Retrieved {len(results)} docs from '{collection_name}'")
            except Exception as e:
                print(f"[pgvector] ⚠ Error searching collection '{collection_name}': {e}")
                continue

        conn.close()

        if not all_results:
            print("[pgvector] ⚠ No results found from any collection")
            return "", prompt_tmpl

        # MITIGATION 1.2: Filter by similarity threshold
        print(f"[pgvector] Applying similarity threshold filter (>= {min_similarity})")
        filtered_results = [r for r in all_results if r.get('similarity', 0) >= min_similarity]
        
        filtered_out = len(all_results) - len(filtered_results)
        if filtered_out > 0:
            print(f"[pgvector] Filtered out {filtered_out} low-relevance documents")
        
        if not filtered_results:
            print(f"[pgvector] ⚠ No documents passed similarity threshold ({min_similarity})")
            filtered_results = all_results
            print(f"[pgvector] ⚠ Using unfiltered results - context may be irrelevant")

        # Sort by similarity and take top_k
        filtered_results.sort(key=lambda x: x.get('similarity', 0), reverse=True)
        top_results = filtered_results[:top_k]

        # Log relevance stats
        avg_similarity = sum(r.get('similarity', 0) for r in top_results) / len(top_results) if top_results else 0
        print(f"[pgvector] Avg similarity of final {len(top_results)} results: {avg_similarity:.3f}")

        # Convert to context string
        context_str = "\n\n".join(r['content'] for r in top_results)

        print(f"[pgvector] Retrieved {len(top_results)} total documents from {len(collection_names)} collection(s)")
        return context_str, prompt_tmpl

    except Exception as e:
        print(f"[retrieval] Error: {e}")
        import traceback
        traceback.print_exc()
        return "", ""

def _format_structured_multi(question: str, context: str, plain_text_answer: str) -> dict:
    """
    Calls GPT-5 once to package a nice multi-response JSON using the context and/or the plain text.
    Never returns raw strings — always the {"response_type":"multi","responses":[...]} shape.
    """
    organizer_prompt = f"""
You are a response organizer. Convert the answer and context below into a JSON object with:
{{
  "response_type": "multi",
  "responses": [
    {{ "type": "text", "content": "..." }},
    {{ "type": "table", "title": "...", "headers": [...], "rows": [[...]] }},
    {{ "type": "echart", "title": "...", "option": {{ ... }} }}
  ]
}}

Rules:
- Prefer a concise business-facing "text" summary first (1–3 sentences).
- Include "table" or "echart" only if it makes the answer clearer (e.g., comparisons, top-N, numeric trends).
- If unsure, return just "text".
- Valid JSON only. No markdown, no JSX, no trailing commas.

Question: {question}

Context (for grounding, use if helpful):
{context}

Answer (from model/tool earlier):
{plain_text_answer}
"""
    org = client.responses.create(
        model="o3",
        input=[{"role": "user", "content": organizer_prompt}]
    )
    try:
        payload = json.loads(org.output_text)
        if isinstance(payload, dict) and payload.get("response_type") == "multi":
            return payload
    except Exception:
        pass
    # ultra-safe fallback
    return {
        "response_type": "multi",
        "responses": [{"type": "text", "content": plain_text_answer or "No response."}]
    }

# ------------------ TOOL FUNCTIONS ------------------ #
def sort_and_display(column=None, ascending=True, limit=5, display_type="table", agent_id=None):
    # Load dataframe for agent
    if agent_id:
        df, err = _load_df_for_agent(agent_id)
    else:
        # Fallback to old method
        df, err = _load_df_from_current_csv()

    if err:
        return {"error": err}

    if column is None or str(column).strip() == "":
        return {"error": "Missing 'column' parameter.", "available_columns": list(df.columns)}

    if column not in df.columns:
        return {"error": f"Column '{column}' not found in the data.", "available_columns": list(df.columns)}

    sorted_df = df.sort_values(by=column, ascending=ascending).head(limit)

    if display_type == "table":
        return {
            "type": "table",
            "title": f"Top {limit} by '{column}'",
            "headers": list(sorted_df.columns),
            "rows": sorted_df.values.tolist()
        }
    elif display_type == "echart":
        return {
            "type": "echart",
            "title": f"Chart by '{column}'",
            "option": {
                "xAxis": {"type": "category", "data": sorted_df.iloc[:, 0].astype(str).tolist()},
                "yAxis": {"type": "value"},
                "series": [{"type": "bar", "data": sorted_df[column].tolist()}]
            }
        }
    return {"error": "Invalid display_type. Use 'table' or 'echart'."}

sort_and_display_tool = {
    "type": "function",
    "name": "sort_and_display",
    "function": {
        "name": "sort_and_display",
        "description": "Sort the dataset by any numeric column and return a table or chart. Works for questions like 'top SKUs by price'.",
        "parameters": {
            "type": "object",
            "properties": {
                "column": {"type": "string", "description": "Column name to sort by (e.g., 'Available Quantity', 'Price (USD)')"},
                "ascending": {"type": "boolean"},
                "limit": {"type": "integer", "default": 5},
                "display_type": {"type": "string", "enum": ["table", "echart"]}
            },
            "required": ["column", "ascending"]
        }
    }
}


registered_tools = {
                    "sort_and_display": sort_and_display
                }


# ------------------ ROUTE ------------------ #
@user_query_bp.route("/user_query", methods=["POST"])
@cross_origin()
def user_query():
    try:
        data = request.get_json(force=True) or {}
        question = (data.get("question") or "").strip()
        agent_id = data.get("agent_id")

        if not question:
            return jsonify({"success": False, "error": "Missing 'question'"}), 400

        table_name = _resolve_table_name_from_payload(data, agent_id)

        if not table_name:
            return jsonify({
                "success": False,
                "error": "table_name could not be resolved. Provide table_name, report_id, dataset_name, or an agent_id with an attached report."
            }), 400

        try:
            from sql_agent.agents.graph import SQLAgent
        except Exception as exc:
            return jsonify({"success": False, "error": f"SQLAgent unavailable: {exc}"}), 500

        skip_summary = bool(data.get("skip_summarization", False))
        conversation_id = data.get("conversation_id") or 1
        try:
            conversation_id = int(conversation_id)
        except (TypeError, ValueError):
            conversation_id = 1

        agent_system = SQLAgent()
        state = agent_system.run(
            user_query=question,
            conversation_id=conversation_id,
            agent_id=agent_id or 1,
            table_name=table_name,
            skip_summarization=skip_summary,
            recursion_limit=data.get("recursion_limit", 100),
        )

        responses = _json_safe(state.get("responses") or [])
        trace = state.get("execution_trace") or []
        rows_returned = len(state.get("query_result") or [])
        success_flag = state.get("error") is None

        payload = {
            "success": success_flag,
            "responses": responses,
            "trace": trace,
            "execution_trace": trace,
            "rows_returned": rows_returned,
            "generated_sql": state.get("generated_sql"),
            "sql": state.get("generated_sql"),
            "agent_id": agent_id,
            "table_name": table_name,
            "response_type": "multi",
        }

        if state.get("error"):
            payload["error"] = state.get("error")

        status_code = 200 if success_flag else 207
        return jsonify(payload), status_code

    except Exception as e:
        return jsonify({"success": False, "error": f"Exception during processing: {str(e)}"}), 500

    

