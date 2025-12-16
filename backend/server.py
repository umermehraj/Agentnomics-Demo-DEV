import os, csv, re, shutil, uuid, traceback
from collections import defaultdict
import pandas as pd
import logging
import io
import hashlib
import time
import math
import socket
from dotenv import load_dotenv
from datetime import date, datetime
from decimal import Decimal
import xml.etree.ElementTree as ET
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(dotenv_path=os.path.join(project_root, '.env'))

from pathlib import Path
import sys
import sys

# ensure backend directory is importable as a top-level package
backend_dir = os.path.join(project_root, "backend")
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)
from csv_ingestion import ingest_tabular_as_documents, ingest_tabular_as_documents_from_bytes
from flask import Flask, request, jsonify, current_app, send_from_directory, send_file, g
from flask_cors import CORS, cross_origin
import json
from llama_index.core import VectorStoreIndex, StorageContext, load_index_from_storage
from llama_index.core.schema import Document
from gpt5_tool_calling import user_query_bp
from flask import send_file
from sqlalchemy import func, text, select
from sqlalchemy.engine.url import make_url
from sqlalchemy.exc import IntegrityError

from openai import OpenAI
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
# from llama_index.llms.openai import ChatOpenAI
# llm = ChatOpenAI(model="gpt-4", temperature=0)

# Database imports
from models import (
    db,
    AgentCategory,
    AgentItem,
    DashboardTile,
    CommonPrompt,
    WorkflowDefinition,
    WorkflowStep,
    WorkflowExecution,
    WorkflowStepExecution,
    IntegrationConfig,
    AppUser,
    AgentRoleAccess,
    AGENT_BUILDER_ACCESS_TAG,
)
# Phase 1 models
from models_phase1 import (
    Agent,
    Report,
    AgentReport,
    DashboardTileV2,
    CAQ,
    VectorDocument,
    AgentHomeTab,
    HomeTab,
    HomeTabMembership,
    ReportLineage,
)
# Import SQL Generation models and blueprint
from models_sql import UploadedFile
from sql_generation.routes import register_blueprint as register_sql_blueprint
from sql_generation.sql_ingest import ingest_csv_for_sql
from sql_generation.table_generator import generate_table_schema

from label_configs import label_configs
from sap_odata import (
    SAPODataClientError,
    SAPODataConfig,
    SAPODataClient,
)
from sendgrid.helpers.mail import Mail
from csv_ingestion import ingest_tabular_as_documents
from llama_index.retrievers.bm25 import BM25Retriever
from llama_index.core.query_engine import RetrieverQueryEngine
from llama_index.core.retrievers import RouterRetriever
from llama_index.core.tools import RetrieverTool
from llama_index.core.selectors import PydanticSingleSelector
from llama_index.core.prompts import PromptTemplate
import sendgrid
import requests
import uuid
import shutil
import traceback
import pandas as pd
import re
import json
from hashlib import sha1
import re

from werkzeug.utils import secure_filename;
from typing import Optional, Dict, Any, List, Set, Tuple
from urllib.parse import urlencode, quote
from functools import wraps
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired

logger = logging.getLogger(__name__)

def _env_flag(name: str, default: str = "false") -> bool:
    """
    Read boolean feature flags from the environment (case-insensitive).
    """
    value = os.getenv(name, default)
    if value is None:
        return False
    return value.strip().lower() in {"1", "true", "yes", "on"}

# Feature flags
SHOW_WORKFLOWS = False  # Set to True to enable workflow features
AUTO_GENERATE_CAQ_ENABLED = _env_flag("AUTO_GENERATE_CAQ_ENABLED", "true")
AUTO_GENERATE_TILES_ENABLED = _env_flag("AUTO_GENERATE_TILES_ENABLED", "true")
SAP_SERVICE_CAQ_TARGET = int(os.getenv("SAP_SERVICE_CAQ_TARGET", "10"))
SAP_SERVICE_TILE_TARGET = int(os.getenv("SAP_SERVICE_TILE_TARGET", "10"))
AUTO_TILE_DEFAULT_COUNT = max(1, int(os.getenv("AUTO_TILE_DEFAULT_COUNT", "10")))
AUTO_TILE_MAX_COUNT = max(
    AUTO_TILE_DEFAULT_COUNT,
    int(os.getenv("AUTO_TILE_MAX_COUNT", "10"))
)

FRONTEND_PUBLIC_DIR = Path(project_root) / "frontend" / "public"
REPORT_STORAGE_DIR = Path(project_root) / "reports"
REPORT_STORAGE_DIR.mkdir(parents=True, exist_ok=True)

def _persist_report_local_copy(
    file_bytes: bytes,
    preferred_name: Optional[str],
    s3_key: Optional[str] = None,
    overwrite: bool = False,
) -> Optional[Path]:
    """
    Persist report bytes to the backend-managed reports directory so downstream
    features (preview tables, /reports downloads, AI queries) can read the CSV locally.
    """
    if not file_bytes:
        return None

    candidate_names: List[str] = []
    if preferred_name:
        candidate_names.append(preferred_name)
    if s3_key:
        s3_basename = Path(s3_key).name
        if s3_basename and s3_basename not in candidate_names:
            candidate_names.append(s3_basename)

    for name in candidate_names:
        sanitized_name = Path(name).name.strip()
        if not sanitized_name:
            continue
        local_path = REPORT_STORAGE_DIR / sanitized_name
        try:
            if not overwrite and local_path.exists():
                return local_path
            local_path.parent.mkdir(parents=True, exist_ok=True)
            local_path.write_bytes(file_bytes)
            print(f"[reports] Stored local CSV copy at {local_path}")
            return local_path
        except Exception as exc:
            print(f"[reports] ?? Failed to store local copy '{local_path}': {exc}")

    return None

SQLITE_DEV_PATH = Path(project_root) / "agentnomics-dev.db"
DEFAULT_SQLITE_URI = f"sqlite:///{SQLITE_DEV_PATH.as_posix()}"

def _build_db_uri_from_env() -> str:
    """
    Construct a PostgreSQL URI from the legacy DB_* environment variables.
    """
    db_host = os.getenv('DB_HOST', 'localhost')
    db_port = os.getenv('DB_PORT', '5432')
    db_name = os.getenv('DB_NAME', 'agentnomics')
    db_user = os.getenv('DB_USER', 'postgres')
    db_password = os.getenv('DB_PASSWORD', 'password')
    return f'postgresql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}'


def _hostname_is_resolvable(db_url: Optional[str]) -> bool:
    """
    Best-effort DNS check so local development can gracefully fall back when offline.
    """
    if not db_url:
        return False
    try:
        parsed = make_url(db_url)
    except Exception:
        return True  # If SQLAlchemy cannot parse it, don't block startup here.

    host = parsed.host
    if not host or host in {"localhost", "127.0.0.1"}:
        return True
    try:
        socket.gethostbyname(host)
        return True
    except OSError:
        return False


def _select_database_uri() -> Tuple[str, Optional[str]]:
    """
    Decide which SQLAlchemy URI to use, preferring the remote database when available
    but falling back to a local option when DNS resolution fails (e.g., offline dev).
    Returns a tuple of (selected_uri, unavailable_primary_uri).
    """
    fallback_uri = (
        os.getenv('LOCAL_DATABASE_URL')
        or os.getenv('DEV_DATABASE_URL')
        or os.getenv('SQLITE_DATABASE_URI')
        or DEFAULT_SQLITE_URI
    )

    candidate_uri = os.getenv('DATABASE_URL') or _build_db_uri_from_env()

    if candidate_uri and _hostname_is_resolvable(candidate_uri):
        return candidate_uri, None

    if candidate_uri and fallback_uri and candidate_uri != fallback_uri:
        host = None
        try:
            host = make_url(candidate_uri).host
        except Exception:
            pass
        logger.warning(
            "Primary database host '%s' is unreachable. Falling back to '%s'.",
            host or "unknown",
            fallback_uri,
        )
        return fallback_uri, candidate_uri

    return fallback_uri, None

app = Flask(__name__, static_folder='../frontend/build', static_url_path='')
CORS(app, origins=["http://localhost:3000"], supports_credentials=True)

# Database configuration
database_url, _ = _select_database_uri()
app.config['SQLALCHEMY_DATABASE_URI'] = database_url
app.config['SECRET_KEY'] = os.getenv('APP_SECRET_KEY') or os.getenv('FLASK_SECRET_KEY') or 'agentnomics-demo-secret'

app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize database
db.init_app(app)

def _ensure_demo_agent_assignments(access_tag: str, desired_assignments: int = 3) -> None:
    """
    Assign a demo access tag to a handful of agents so scoped users see content.
    Only runs when no assignments currently exist for the tag.
    """
    normalized_tag = (access_tag or "").strip().lower()
    if not normalized_tag:
        return

    existing = AgentRoleAccess.query.filter_by(access_tag=normalized_tag).count()
    if existing:
        return

    target_count = max(1, desired_assignments or 1)
    candidate_rows = (
        db.session.query(Agent.id)
        .filter(Agent.level == 0)
        .order_by(func.random())
        .limit(target_count)
        .all()
    )
    if not candidate_rows:
        return

    for (agent_id,) in candidate_rows:
        db.session.add(AgentRoleAccess(agent_id=agent_id, access_tag=normalized_tag))
    db.session.commit()

def _bootstrap_demo_accounts():
    """
    Ensure there is at least one admin and one regular user for demo purposes.
    """
    admin_email = (os.getenv('DEMO_ADMIN_EMAIL') or 'admin@agentnomics.local').strip().lower()
    admin_password = os.getenv('DEMO_ADMIN_PASSWORD') or 'admin123'
    user_email = (os.getenv('DEMO_USER_EMAIL') or 'user@agentnomics.local').strip().lower()
    user_password = os.getenv('DEMO_USER_PASSWORD') or 'user123'
    user_two_email = (os.getenv('DEMO_USER_TWO_EMAIL') or 'sales@agentnomics.local').strip().lower()
    user_two_password = os.getenv('DEMO_USER_TWO_PASSWORD') or 'sales123'
    p3_email = (os.getenv('DEMO_P3_EMAIL') or 'p3@agentnomics.local').strip().lower()
    p3_password = os.getenv('DEMO_P3_PASSWORD') or 'p3demo123'
    p3_access_tag = (os.getenv('DEMO_P3_ACCESS_TAG') or 'p3_demo').strip().lower()

    created = False
    if admin_email:
        existing_admin = db.session.execute(
            select(AppUser).filter_by(email=admin_email)
        ).scalar_one_or_none()
        if not existing_admin:
            admin_user = AppUser(
                email=admin_email,
                full_name='Demo Admin',
                role='admin',
                access_tags=['all'],
            )
            admin_user.set_password(admin_password)
            db.session.add(admin_user)
            created = True

    if user_email:
        existing_user = db.session.execute(
            select(AppUser).filter_by(email=user_email)
        ).scalar_one_or_none()
        if not existing_user:
            regular_user = AppUser(
                email=user_email,
                full_name='Demo Finance User',
                role='user',
                access_tags=['finance'],
            )
            regular_user.set_password(user_password)
            db.session.add(regular_user)
            created = True

    if user_two_email:
        existing_second_user = db.session.execute(
            select(AppUser).filter_by(email=user_two_email)
        ).scalar_one_or_none()
        if not existing_second_user:
            second_user = AppUser(
                email=user_two_email,
                full_name='Demo Sales User',
                role='user',
                access_tags=['sales'],
            )
            second_user.set_password(user_two_password)
            db.session.add(second_user)
            created = True

    if p3_email:
        existing_p3 = db.session.execute(
            select(AppUser).filter_by(email=p3_email)
        ).scalar_one_or_none()
        desired_tags = sorted({
            tag for tag in [p3_access_tag, AGENT_BUILDER_ACCESS_TAG]
            if (tag or "").strip()
        })
        if not existing_p3:
            p3_user = AppUser(
                email=p3_email,
                full_name='P3 Demo User',
                role='user',
                access_tags=desired_tags,
            )
            p3_user.set_password(p3_password)
            db.session.add(p3_user)
            created = True
        else:
            current_tags = {
                (tag or '').strip().lower()
                for tag in (existing_p3.access_tags or [])
                if (tag or '').strip()
            }
            missing_tags = False
            for tag in desired_tags:
                if tag not in current_tags:
                    current_tags.add(tag)
                    missing_tags = True
            if missing_tags:
                existing_p3.access_tags = sorted(current_tags)
                created = True

    if created:
        db.session.commit()
    if p3_access_tag:
        _ensure_demo_agent_assignments(p3_access_tag, desired_assignments=4)

# Create tables if they don't exist
with app.app_context():
    db.create_all()
    _bootstrap_demo_accounts()

app.register_blueprint(user_query_bp)

# Register workflow API blueprint (only if enabled)
if SHOW_WORKFLOWS:
    from workflow_system.api import workflow_bp
    app.register_blueprint(workflow_bp)

# Register SQL Generation blueprint
register_sql_blueprint(app)

# DEPRECATED: Global state variables removed in favor of agent_id-based context
# See /api/agents/{agent_id}/context and /user_query with agent_id parameter


def _slugify_dash(label: str) -> str:
    return (label or "").strip().lower().replace(" ", "-")

def prettify_filename(filename: str) -> str:
    name = filename.rsplit(".", 1)[0]  # drop extension
    name = re.sub(r"[-_]+", " ", name).title()
    return name

def slugify_filename(filename: str) -> str:
    import re
    name = filename.rsplit(".", 1)[0]  # drop extension
    name = re.sub(r"[^a-zA-Z0-9]+", "-", name).strip("-").lower()
    return f"{name}.csv"


def _normalize_csv_header(header: Optional[str]) -> str:
    if header is None:
        return ""
    return re.sub(r"[^a-z0-9]+", "_", header.strip().lower()).strip("_")


def _decode_csv_bytes(csv_bytes: bytes, filename: Optional[str] = None) -> str:
    label = filename or "uploaded CSV"
    if not csv_bytes or not csv_bytes.strip():
        raise ValueError(f"{label} is empty.")
    for encoding in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return csv_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"Unable to decode {label}. Please upload a UTF-8 CSV file.")


def _read_csv_rows(
    csv_bytes: bytes,
    filename: Optional[str] = None,
    *,
    alias_map: Optional[Dict[str, str]] = None,
    fallback_headers: Optional[List[str]] = None,
) -> Tuple[List[str], List[Tuple[int, Dict[str, str]]]]:
    """
    Decode a CSV upload into normalized headers and row dictionaries that include
    the source line number for better error messages. If the file does not
    include a recognizable header row we can fall back to a provided schema.
    """
    decoded = _decode_csv_bytes(csv_bytes, filename)
    stream = io.StringIO(decoded)
    reader = csv.reader(stream)
    raw_rows: List[List[str]] = []
    for row in reader:
        if not row or not any(cell.strip() for cell in row):
            continue
        raw_rows.append(row)

    if not raw_rows:
        raise ValueError(f"{filename or 'CSV file'} is empty.")

    header_candidate = raw_rows[0]
    normalized_candidate = [_normalize_csv_header(cell) for cell in header_candidate]

    has_named_header = False
    if alias_map:
        for cell in normalized_candidate:
            if alias_map.get(cell):
                has_named_header = True
                break

    use_fallback = False
    if not has_named_header and fallback_headers and len(header_candidate) == len(fallback_headers):
        use_fallback = True

    if use_fallback:
        normalized_headers = [_normalize_csv_header(field) for field in fallback_headers]
        data_rows = raw_rows
        starting_line = 1
    else:
        normalized_headers = normalized_candidate
        data_rows = raw_rows[1:]
        starting_line = 2
        if not normalized_headers or not any(normalized_headers):
            raise ValueError(f"{filename or 'CSV file'} is missing a header row.")

    if not data_rows:
        raise ValueError(f"{filename or 'CSV file'} does not contain any data rows.")

    rows: List[Tuple[int, Dict[str, str]]] = []
    for offset, raw_row in enumerate(data_rows):
        line_number = starting_line + offset
        normalized_row: Dict[str, str] = {}
        row_has_value = False
        for idx, header in enumerate(normalized_headers):
            if not header:
                continue
            value = raw_row[idx] if idx < len(raw_row) else ""
            normalized_value = (value or "").strip()
            if normalized_value:
                row_has_value = True
            normalized_row[header] = normalized_value
        if row_has_value:
            rows.append((line_number, normalized_row))

    if not rows:
        raise ValueError(f"{filename or 'CSV file'} does not contain any data rows.")

    return normalized_headers, rows


CAQ_CSV_ALIAS_MAP: Dict[str, str] = {
    "name": "name",
    "title": "name",
    "question_name": "name",
    "prompt": "prompt",
    "question": "prompt",
    "caq": "prompt",
    "category": "category",
    "group": "category",
    "section": "category",
    "scope": "scope",
    "level": "scope",
    "order": "order_index",
    "order_index": "order_index",
    "sequence": "order_index",
    "position": "order_index",
    "report": "report_title",
    "report_title": "report_title",
    "report_name": "report_title",
    "dataset": "report_title",
    "dataset_name": "report_title",
    "report_file": "report_filename",
    "file": "report_filename",
    "file_name": "report_filename",
    "filename": "report_filename",
    "report_filename": "report_filename",
    "report_id": "report_id",
    "dataset_id": "report_id",
    "report_order": "report_order",
    "dataset_order": "report_order",
    "variables": "variables",
}
CAQ_REQUIRED_FIELDS = {"name", "prompt"}

TILE_CSV_ALIAS_MAP: Dict[str, str] = {
    "name": "name",
    "title": "name",
    "tile": "name",
    "query": "query_text",
    "query_text": "query_text",
    "prompt": "query_text",
    "question": "query_text",
    "sql": "query_text",
    "description": "description",
    "details": "description",
    "tab": "tab_name",
    "tab_name": "tab_name",
    "tab_label": "tab_name",
    "tabnumber": "tab_number",
    "tab_number": "tab_number",
    "tab_index": "tab_number",
    "group": "group_number",
    "group_number": "group_number",
    "section": "group_number",
    "order": "order_index",
    "order_index": "order_index",
    "position": "order_index",
    "chart": "chart_type",
    "chart_type": "chart_type",
    "chart_config": "chart_config",
    "config": "chart_config",
    "query_type": "query_type",
    "variables": "variables",
}
TILE_REQUIRED_FIELDS = {"name", "query_text"}


def _canonicalize_row(row: Dict[str, str], alias_map: Dict[str, str]) -> Dict[str, str]:
    canonical: Dict[str, str] = {}
    for key, value in row.items():
        canonical_key = alias_map.get(key)
        if canonical_key:
            canonical[canonical_key] = value
    return canonical


def _canonical_fields_in_headers(headers: List[str], alias_map: Dict[str, str]) -> Set[str]:
    canonical: Set[str] = set()
    for header in headers:
        canonical_key = alias_map.get(header)
        if canonical_key:
            canonical.add(canonical_key)
    return canonical


def _normalize_report_reference(value: Optional[str]) -> str:
    if value is None:
        return ""
    return re.sub(r"[^a-z0-9]+", "", value.strip().lower())


def _report_lookup_keys(value: Optional[str]) -> Set[str]:
    keys: Set[str] = set()
    if not value:
        return keys
    raw = value.strip()
    if not raw:
        return keys
    lowered = raw.lower()
    keys.add(lowered)
    normalized = _normalize_report_reference(raw)
    if normalized:
        keys.add(normalized)
    if "." in raw:
        without_ext = raw.rsplit(".", 1)[0].strip().lower()
        if without_ext:
            keys.add(without_ext)
            collapsed = _normalize_report_reference(without_ext)
            if collapsed:
                keys.add(collapsed)
    return keys


def _build_report_lookup(file_payloads: List[Dict[str, Any]]) -> Dict[str, int]:
    """
    Create a dictionary of possible report references -> report_id so custom CAQ
    files can target the correct dataset.
    """
    lookup: Dict[str, int] = {}
    for index, payload in enumerate(file_payloads, start=1):
        report_id = payload.get("report_id")
        if not report_id:
            continue
        for key in (str(report_id), f"id:{report_id}", str(index), f"order:{index}"):
            lookup[key] = report_id
        for candidate in (
            payload.get("report_title"),
            payload.get("filename"),
            payload.get("original_filename"),
        ):
            for key in _report_lookup_keys(candidate):
                lookup[key] = report_id
    return lookup


def _match_report_lookup(reference: Optional[str], lookup: Dict[str, int]) -> Optional[int]:
    if not reference:
        return None
    candidates: Set[str] = set()
    reference = reference.strip()
    if not reference:
        return None
    candidates.add(reference)
    candidates.add(reference.lower())
    candidates.update(_report_lookup_keys(reference))
    digits = re.sub(r"[^0-9]", "", reference)
    if digits:
        candidates.add(digits)
        candidates.add(f"order:{int(digits)}")
    for key in candidates:
        if not key:
            continue
        report_id = lookup.get(key)
        if report_id is not None:
            return report_id
    return None


def _load_json_field(
    value: str,
    *,
    field_label: str,
    line_number: int,
    expect_object: bool = False,
) -> Any:
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"{field_label} on row {line_number} is not valid JSON ({exc.msg})."
        ) from exc
    if expect_object and parsed is not None and not isinstance(parsed, dict):
        raise ValueError(
            f"{field_label} on row {line_number} must be a JSON object ({{}})."
        )
    return parsed


def load_custom_caqs_from_csv(
    csv_bytes: bytes,
    agent_id: int,
    report_lookup: Dict[str, int],
    *,
    filename: Optional[str] = None,
) -> List[CAQ]:
    headers, rows = _read_csv_rows(
        csv_bytes,
        filename,
        alias_map=CAQ_CSV_ALIAS_MAP,
        fallback_headers=["name", "prompt"],
    )
    present_fields = _canonical_fields_in_headers(headers, CAQ_CSV_ALIAS_MAP)
    missing = [field for field in CAQ_REQUIRED_FIELDS if field not in present_fields]
    if missing:
        raise ValueError(
            f"{filename or 'CAQ CSV'} is missing required column(s): {', '.join(missing)}."
        )

    caqs: List[CAQ] = []
    sequence_map: Dict[Tuple[Optional[int], str], int] = defaultdict(int)

    for line_number, raw_row in rows:
        row = _canonicalize_row(raw_row, CAQ_CSV_ALIAS_MAP)
        name = row.get("name")
        prompt = row.get("prompt")
        if not name or not prompt:
            raise ValueError(
                f"Row {line_number} in {filename or 'CAQ CSV'} is missing a name or prompt."
            )

        scope = (row.get("scope") or "").strip().lower()
        if scope not in {"agent", "report"}:
            scope = None

        report_id: Optional[int] = None
        report_label = None

        if row.get("report_id"):
            try:
                report_id = int(row["report_id"])
            except ValueError:
                raise ValueError(
                    f"Row {line_number}: report_id '{row['report_id']}' is not a valid integer."
                )

        if report_id is None and row.get("report_order"):
            report_id = _match_report_lookup(row["report_order"], report_lookup)

        for key in ("report_filename", "report_title"):
            if report_id is None and row.get(key):
                resolved = _match_report_lookup(row[key], report_lookup)
                if resolved:
                    report_id = resolved
                    report_label = row[key]

        if report_id is None and scope == "report":
            raise ValueError(
                f"Row {line_number}: scope is 'report' but no matching dataset was found "
                f"for value '{row.get('report_title') or row.get('report_filename') or row.get('report_order')}'."
            )

        category = row.get("category")
        if not category:
            category = "Agent Overview" if report_id is None else (report_label or "Report Insights")

        order_index = None
        if row.get("order_index"):
            try:
                order_index = int(row["order_index"])
            except ValueError:
                raise ValueError(
                    f"Row {line_number}: order_index '{row['order_index']}' must be an integer."
                )

        key = (report_id, category.lower())
        if order_index is None:
            order_index = sequence_map[key]
        sequence_map[key] = max(sequence_map[key], order_index + 1)

        variables: Dict[str, Any] = {}
        if row.get("variables"):
            variables_value = _load_json_field(
                row["variables"],
                field_label="variables",
                line_number=line_number,
                expect_object=True,
            )
            variables = variables_value or {}

        caq = CAQ(
            agent_id=agent_id,
            report_id=report_id,
            name=name,
            prompt=prompt,
            category=category,
            order_index=order_index,
            variables=variables or {},
        )
        caqs.append(caq)

    return caqs


def load_custom_tiles_from_csv(
    csv_bytes: bytes,
    agent_id: int,
    *,
    filename: Optional[str] = None,
) -> List[DashboardTileV2]:
    headers, rows = _read_csv_rows(
        csv_bytes,
        filename,
        alias_map=TILE_CSV_ALIAS_MAP,
        fallback_headers=["name", "query_text"],
    )
    present_fields = _canonical_fields_in_headers(headers, TILE_CSV_ALIAS_MAP)
    missing = [field for field in TILE_REQUIRED_FIELDS if field not in present_fields]
    if missing:
        raise ValueError(
            f"{filename or 'Dashboard tile CSV'} is missing required column(s): {', '.join(missing)}."
        )

    tiles: List[DashboardTileV2] = []
    tab_order_map: Dict[str, int] = {}
    order_counters: Dict[Tuple[str, int], int] = defaultdict(int)

    for line_number, raw_row in rows:
        row = _canonicalize_row(raw_row, TILE_CSV_ALIAS_MAP)
        name = row.get("name")
        query_text = row.get("query_text")
        if not name or not query_text:
            raise ValueError(
                f"Row {line_number} in {filename or 'tile CSV'} is missing a name or query."
            )

        tab_name = row.get("tab_name") or "Overview"
        normalized_tab = (tab_name or "Overview").strip().lower() or "overview"

        tab_number = None
        if row.get("tab_number"):
            try:
                tab_number = int(row["tab_number"])
            except ValueError:
                raise ValueError(
                    f"Row {line_number}: tab_number '{row['tab_number']}' must be an integer."
                )
        if tab_number is None:
            if normalized_tab not in tab_order_map:
                tab_order_map[normalized_tab] = len(tab_order_map)
            tab_number = tab_order_map[normalized_tab]

        group_number = 0
        if row.get("group_number"):
            try:
                group_number = int(row["group_number"])
            except ValueError:
                raise ValueError(
                    f"Row {line_number}: group_number '{row['group_number']}' must be an integer."
                )

        order_index = None
        if row.get("order_index"):
            try:
                order_index = int(row["order_index"])
            except ValueError:
                raise ValueError(
                    f"Row {line_number}: order_index '{row['order_index']}' must be an integer."
                )
        key = (normalized_tab, group_number)
        if order_index is None:
            order_index = order_counters[key]
        order_counters[key] = max(order_counters[key], order_index + 1)

        query_type = (row.get("query_type") or "natural").strip().lower()
        if query_type not in {"natural", "sql"}:
            query_type = "natural"

        variables: Dict[str, Any] = {}
        if row.get("variables"):
            variables_value = _load_json_field(
                row["variables"],
                field_label="variables",
                line_number=line_number,
                expect_object=True,
            )
            variables = variables_value or {}

        chart_config = None
        if row.get("chart_config"):
            config_value = _load_json_field(
                row["chart_config"],
                field_label="chart_config",
                line_number=line_number,
            )
            chart_config = config_value

        tile = DashboardTileV2(
            agent_id=agent_id,
            name=name,
            description=row.get("description"),
            query_text=query_text,
            query_type=query_type,
            variables=variables or {},
            chart_type=row.get("chart_type"),
            chart_config=chart_config,
            tab_number=tab_number,
            tab_name=tab_name,
            group_number=group_number,
            order_index=order_index,
        )
        tiles.append(tile)

    return tiles


AUTH_TOKEN_MAX_AGE = int(os.getenv("AUTH_TOKEN_MAX_AGE", "43200"))  # 12 hours default
_TOKEN_SERIALIZER = None


def _get_token_serializer() -> URLSafeTimedSerializer:
    global _TOKEN_SERIALIZER
    if _TOKEN_SERIALIZER is None:
        secret = app.config.get("SECRET_KEY") or "agentnomics-demo-secret"
        _TOKEN_SERIALIZER = URLSafeTimedSerializer(secret, salt="agentnomics-auth")
    return _TOKEN_SERIALIZER


def _issue_auth_token(user: AppUser) -> str:
    serializer = _get_token_serializer()
    return serializer.dumps({"uid": user.id})


def _decode_auth_token(token: str) -> Optional[Dict[str, Any]]:
    serializer = _get_token_serializer()
    try:
        return serializer.loads(token, max_age=AUTH_TOKEN_MAX_AGE)
    except (BadSignature, SignatureExpired):
        return None


def get_current_user() -> Optional[AppUser]:
    """
    Resolve the current user from the Authorization header or auth_token cookie.
    Result is cached on flask.g for this request.
    """
    cached = getattr(g, "_current_user", None)
    if cached is not None or hasattr(g, "_current_user"):
        return cached

    token = None
    auth_header = request.headers.get("Authorization") or ""
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
    if not token:
        token = request.cookies.get("auth_token")
    if not token:
        g._current_user = None
        return None

    payload = _decode_auth_token(token)
    if not payload or "uid" not in payload:
        g._current_user = None
        return None

    user = db.session.get(AppUser, payload["uid"])
    g._current_user = user
    return user


def _require_login():
    user = get_current_user()
    if user is None:
        return None, (jsonify({"error": "Authentication required"}), 401)
    if not user.is_active:
        return None, (jsonify({"error": "Account disabled"}), 403)
    return user, None


def _require_admin():
    user, error = _require_login()
    if error:
        return None, error
    if user.role != "admin":
        return None, (jsonify({"error": "Admin access required"}), 403)
    return user, None


def _require_agent_builder():
    user, error = _require_login()
    if error:
        return None, error
    if not user.has_builder_privileges():
        return None, (jsonify({"error": "Agent builder access required"}), 403)
    return user, None


def _get_agent_access_map() -> Dict[int, Set[str]]:
    cached = getattr(g, "_agent_access_map", None)
    if cached is not None:
        return cached
    rows = AgentRoleAccess.query.all()
    access_map: Dict[int, Set[str]] = {}
    for row in rows:
        access_map.setdefault(row.agent_id, set()).add((row.access_tag or "").strip().lower())
    g._agent_access_map = access_map
    return access_map


def _user_can_access_agent(user: AppUser, agent_id: int) -> bool:
    if user is None:
        return False
    if user.role == "admin":
        return True
    access_map = _get_agent_access_map()
    agent_tags = access_map.get(agent_id)
    if not agent_tags:
        # Default to no access for non-admins when no tags configured.
        return False
    user_tags = {tag.strip().lower() for tag in (user.access_tags or []) if tag}
    return bool(user_tags.intersection(agent_tags))


def _require_agent_access(agent_id: int):
    user, error = _require_login()
    if error:
        return None, error
    if not _user_can_access_agent(user, agent_id):
        return None, (jsonify({"error": "Access denied for this agent"}), 403)
    return user, None


def _replace_agent_role_assignments(agent_id: int, access_tags: Optional[List[str]], auto_commit: bool = True) -> List[str]:
    """
    Replace all role assignments for an agent.
    """
    cleaned = sorted({(tag or "").strip().lower() for tag in (access_tags or []) if (tag or "").strip()})
    AgentRoleAccess.query.filter_by(agent_id=agent_id).delete()
    for tag in cleaned:
        db.session.add(AgentRoleAccess(agent_id=agent_id, access_tag=tag))
    if auto_commit:
        db.session.commit()
    else:
        db.session.flush()
    # Reset cache for current request
    if hasattr(g, "_agent_access_map"):
        delattr(g, "_agent_access_map")
    return cleaned


def _derive_sap_context_from_report(report: Report) -> Optional[Dict[str, Any]]:
    """
    Best-effort SAP lineage reconstruction for legacy reports that predate the
    report_lineage table. Returns None if no service level metadata can be
    inferred.
    """
    if report is None:
        return None

    columns_meta = report.columns if isinstance(report.columns, dict) else {}
    if columns_meta:
        sap_ctx = columns_meta.get("sap_context")
        if isinstance(sap_ctx, dict) and sap_ctx.get("service_id"):
            return {k: v for k, v in sap_ctx.items() if v not in (None, "", [])}

    description = (report.description or "").strip()
    service_id = None
    entity_set_label = None

    if description:
        service_match = re.search(r"service\s+([A-Za-z0-9_]+)", description, re.IGNORECASE)
        if service_match:
            service_id = service_match.group(1)
        entity_match = re.search(r"entity\s*set\s+([A-Za-z0-9_]+)", description, re.IGNORECASE)
        if entity_match:
            entity_set_label = entity_match.group(1)

    title = (report.title or "").strip()
    if title:
        if not service_id and "_SRV" in title.upper():
            service_id = title.split(" - ", 1)[0].strip()
        if not entity_set_label and " - " in title:
            entity_set_label = title.split(" - ", 1)[1].strip()

    if not service_id:
        path_hint = report.s3_key or ""
        match = re.search(r"/([A-Za-z0-9_]+_SRV[0-9A-Za-z_]*)", path_hint, re.IGNORECASE)
        if match:
            service_id = match.group(1)

    filename_root = (report.original_filename or "").rsplit(".", 1)[0]
    if not entity_set_label and filename_root:
        entity_set_label = filename_root

    if not service_id:
        return None

    sap_context = {
        "service_id": service_id,
        "service_title": service_id,
        "service_role": None,
        "service_url": None,
        "entity_set_id": entity_set_label,
        "entity_set_label": entity_set_label,
        "entity_set_description": description or entity_set_label,
    }
    return {k: v for k, v in sap_context.items() if v not in (None, "", [])}


def _fetch_lineage_map(report_ids):
    if not report_ids:
        return {}

    rows = ReportLineage.query.filter(ReportLineage.report_id.in_(report_ids)).all()
    lineage_map = {row.report_id: row.to_dict() for row in rows}

    missing_ids = [rid for rid in report_ids if rid not in lineage_map]
    if missing_ids:
        fallback_reports = Report.query.filter(Report.id.in_(missing_ids)).all()
        for report in fallback_reports:
            sap_context = _derive_sap_context_from_report(report)
            if sap_context:
                lineage_map[report.id] = sap_context

    return lineage_map


def _serialize_report_nav_item(report: Report, lineage=None) -> Optional[Dict[str, Any]]:
    if report is None:
        return None
    item = {
        'id': report.id,
        'title': report.title,
        'icon': report.icon or 'FileSpreadsheet',
        'path': f'stores/{report.title.upper().replace(" ", "-")}',
        'file': f'/reports/{report.original_filename}',
        'description': report.description or ''
    }
    if lineage:
        item['sap_context'] = lineage
    return item


def sanitize_preview_value(value):
    """
    Convert DataFrame preview values into JSON-safe Python primitives.
    Replaces NaN/NaT with None and normalizes numpy/pandas scalars.
    """
    if value is None:
        return None

    if isinstance(value, (datetime, date)):
        return value.isoformat()

    if isinstance(value, (pd.Timestamp, pd.Timedelta)):
        if pd.isna(value):
            return None
        return value.isoformat()

    if isinstance(value, dict):
        return {k: sanitize_preview_value(v) for k, v in value.items()}

    if isinstance(value, (list, tuple)):
        return [sanitize_preview_value(v) for v in value]

    try:
        if pd.isna(value):  # Handles numpy.nan, pandas.NA, etc.
            return None
    except Exception:
        pass

    if hasattr(value, "item"):
        try:
            return sanitize_preview_value(value.item())
        except Exception:
            pass

    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return float(value)

    if isinstance(value, (int, bool, str)):
        return value

    if hasattr(value, "isoformat") and callable(getattr(value, "isoformat")):
        try:
            return value.isoformat()
        except Exception:
            pass

    return str(value)


def sanitize_preview_column(column_name, index):
    """
    Ensure preview column headers are JSON-safe strings with sensible fallbacks.
    """
    sanitized = sanitize_preview_value(column_name)
    if sanitized is None:
        return f"column_{index + 1}"
    if isinstance(sanitized, str):
        normalized = sanitized.strip()
        if not normalized:
            return f"column_{index + 1}"
        return normalized
    return str(sanitized)


def normalize_home_tab(tab_name: Optional[str]) -> str:
    """
    Normalize a user-supplied home tab name. Default to 'General' when blank.
    """
    if not tab_name:
        return "General"
    cleaned = tab_name.strip()
    return cleaned or "General"


def get_or_create_home_tab_record(tab_name: Optional[str]) -> tuple[Optional[HomeTab], bool]:
    """
    Fetch or create a reusable HomeTab record with the provided name.
    Returns a tuple of (HomeTab instance or None, created_flag).
    """
    normalized = normalize_home_tab(tab_name)
    if not normalized:
        return None, False

    existing = HomeTab.query.filter(func.lower(HomeTab.name) == normalized.lower()).first()
    if existing:
        return existing, False

    new_tab = HomeTab(name=normalized)
    db.session.add(new_tab)
    db.session.flush()
    return new_tab, True


def ensure_agent_tab_membership(
    agent: Agent,
    tab_name: Optional[str],
    agent_order: Optional[int] = None,
    tab_order: Optional[int] = None
) -> tuple[Optional[HomeTabMembership], bool]:
    """
    Ensure an agent is connected to the reusable HomeTab matching tab_name.
    Returns (membership_or_none, created_flag).
    """
    if agent is None:
        return None, False

    tab, _ = get_or_create_home_tab_record(tab_name)
    if tab is None:
        return None, False

    if tab_order is not None:
        if tab.tab_order is None or tab_order < tab.tab_order:
            tab.tab_order = tab_order

    membership = next(
        (m for m in agent.tab_memberships if m.tab_id == tab.id),
        None
    )
    created = False
    if membership is None:
        membership = HomeTabMembership(agent_id=agent.id, tab_id=tab.id)
        membership.agent = agent
        membership.tab = tab
        db.session.add(membership)
        created = True

    if agent_order is not None:
        membership.agent_order = agent_order

    return membership, created


def sync_primary_home_tab_memberships() -> None:
    """
    Mirror legacy AgentHomeTab assignments into reusable HomeTabMembership records.
    """
    assignments = AgentHomeTab.query.all()
    created_any = False

    for assignment in assignments:
        agent = assignment.agent
        if agent is None:
            agent = Agent.query.filter_by(id=assignment.agent_id).first()
        if agent is None:
            continue

        _, created = ensure_agent_tab_membership(
            agent,
            assignment.tab_name,
            agent_order=assignment.agent_order,
            tab_order=assignment.tab_order
        )
        if created:
            created_any = True

    level_0_agents = Agent.query.filter_by(level=0).all()
    for agent in level_0_agents:
        if agent.tab_memberships:
            continue

        preferred_tab = None
        if agent.home_tab_assignment and agent.home_tab_assignment.tab_name:
            preferred_tab = agent.home_tab_assignment.tab_name

        _, created = ensure_agent_tab_membership(agent, preferred_tab)
        if created:
            created_any = True

    if created_any:
        db.session.commit()


def upsert_agent_home_tab(
    agent: Agent,
    tab_name: Optional[str],
    tab_order: Optional[int] = None,
    agent_order: Optional[int] = None
) -> AgentHomeTab:
    """
    Create or update the home tab assignment for an agent.
    """
    normalized_name = normalize_home_tab(tab_name)
    assignment = AgentHomeTab.query.filter_by(agent_uuid=agent.uuid).first()

    if assignment is None:
        assignment = AgentHomeTab(
            agent_id=agent.id,
            agent_uuid=agent.uuid,
            tab_name=normalized_name
        )
        # Explicitly link relationship so agent.home_tab_assignment reflects the new record
        assignment.agent = agent
        db.session.add(assignment)
    else:
        assignment.tab_name = normalized_name
        assignment.agent_id = agent.id
        assignment.agent_uuid = agent.uuid
        if assignment.agent is None:
            assignment.agent = agent

    if tab_order is not None:
        assignment.tab_order = tab_order
    if agent_order is not None:
        assignment.agent_order = agent_order

    ensure_agent_tab_membership(
        agent,
        normalized_name,
        agent_order=agent_order,
        tab_order=tab_order
    )

    return assignment


# Currently not in use
# TODO: Figure out how to best pass context and use it in the actions
def get_latest_ai_response():
    try:
        # Go and read from the file used to store the latest AI response
        project_root = os.path.dirname(os.path.abspath(__file__)) 
        backend_dir = os.path.join(project_root, "backend")
        file_path = os.path.join(backend_dir, "shared_response.txt")
        
        print("[actions.py] Reading from file path:", file_path)

        with open(file_path, "r", encoding="utf-8") as f:
            data = f.read()
            # print("[actions.py] latest context", data[:100]) printing out a few characters for debugging
            return data
    except FileNotFoundError:
        print("[actions.py] File not found")
        return ""
    except Exception as e:
        print("[actions.py] Error reading file:", e)
        return ""


# Recieves JSON array of actions from the frontend and executes them
@app.route("/execute", methods=["POST"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def execute():
    data = request.get_json()
    user_input = data.get("question", "").strip()

    if not user_input:
        return jsonify({"response": "No input provided."}), 400

    try:
        actions = json.loads(user_input)
    except Exception as e:
        return jsonify({"response": "Invalid action format sent from frontend."}), 400

    result = process_actions(actions)
    return jsonify(result)


# Logic to process a list of actions.
# Used with both the /execute endpoint and the forward_to_actions_execute function.
# /execute is invoked by the frontend to execute actions directly,
# while forward_to_actions_execute is invoked by the LLM to generate actions based on user input
def process_actions(actions):
    """

    """
    responses = []

    for action in actions:
        name = action.get("action")
        params = action.get("params", {})

        func = action_map.get(name)
        if func:
            try:
                result = func(**params)
                if isinstance(result, dict):
                    responses.append(result)
                else:
                    responses.append({
                        "type": "text",
                        "content": str(result)
                    })
            except Exception as e:
                responses.append({
                    "type": "text",
                    "content": f"? Error executing {name}: {e}"
                })
        else:
            responses.append({
                "type": "text",
                "content": f"?? Unknown action: {name}"
            })

    return {
        "response_type": "multi",
        "responses": responses
    }


# Handles the output from the LLM and processes it into actions
def handle_actions(output):
    try:
        actions = json.loads(output)
    except json.JSONDecodeError as e:
        print("[actions.py] JSON decode error:", e)
        return {
            "response_type": "multi",
            "responses": [{
                "type": "text",
                "content": "Invalid JSON format returned by model."
            }]
        }

    return process_actions(actions)


# Logic for handling the email sending action through SendGrid
# Currently hardcoded to use anas@agentnomics.ai
# TODO: Once we have a user management system, this should be dynamically replaced with the user's email
def send_email(to, subject, body):
    api_key = os.getenv("SENDGRID_API_KEY")
    if not api_key:
        return "Error: SENDGRID_API_KEY not set in environment."

    sg = sendgrid.SendGridAPIClient(api_key=api_key)

    email = Mail(
        from_email='anas@agentnomics.ai',  # right now this is the only email that works
        to_emails=to,
        subject=subject,
        plain_text_content=body
    )

    try:
        response = sg.send(email)
        return f"Email sent to {to}. Status code: {response.status_code}"
    except Exception as e:
        return f"Failed to send email: {str(e)}"
    

# Placeholder for future logic for handling the ABAP code execution action
# TODO: Actually implement ABAP code execution logic
def push_abap(code):
    # abap_prompt = PromptTemplate.from_template("""
    #     You are a helpful assistant that generates ABAP code based on this input:

    #     Description: "{input}"
    # """)
    # abap_code = llm.invoke(abap_prompt.format(input=description))
    return f"ABAP Code Executed:\n{code}"


# Logic for sending a message to a Slack channel using a webhook
# Currently hardcoded to send to the #demo-testing channel
def send_slack_message(text):
    webhook_url = os.getenv("SLACK_WEBHOOK_URL")
    if not webhook_url:
        return "Error: SLACK_WEBHOOK_URL not set in environment."

    payload = {
        "text": text
    }

    try:
        response = requests.post(webhook_url, json=payload)
        if response.status_code == 200:
            return f"Slack message sent to the #demo-testing channel."
        else:
            return f"Slack message failed. Status code: {response.status_code}, Response: {response.text}"
    except Exception as e:
        return f"Error sending Slack message: {str(e)}"


# Logic for generating a echart
# Currently just returns a JSON structure that the frontend can use to render a chart
def generate_chart(type, title, **kwargs):
    x = kwargs.get("x") or kwargs.get("x-axis") or []
    y = kwargs.get("y") or kwargs.get("y-axis") or []
    return {
        "type": "echart",
        "title": title,
        "option": {
            "xAxis": {"type": "category", "data": [str(v) for v in x]},
            "yAxis": {"type": "value"},
            "series": [{"type": type or "bar", "data": y}]
        }
    }



# DEPRECATED: Legacy function - use tools in gpt5_tool_calling.py with agent_id instead
def generate_top_quantity_table():
    csv_path = getattr(current_app, "CURRENT_CSV_PATH", None)
    if not csv_path or not os.path.exists(csv_path):
        return {"type": "text", "content": "?? No CSV data loaded. Please select a report first."}

    df = pd.read_csv(csv_path)

    # Try to find quantity-related column
    quantity_cols = [col for col in df.columns if 'quantity' in col.lower() or 'qty' in col.lower() or 'available' in col.lower()]
    if not quantity_cols:
        return {"type": "text", "content": "?? No quantity-related columns found in this report."}

    quantity_col = quantity_cols[0]

    # Try to find SKU and Description columns
    sku_col = next((col for col in df.columns if 'sku' in col.lower() or 'id' in col.lower()), df.columns[0])
    desc_col = next((col for col in df.columns if 'description' in col.lower() or 'name' in col.lower()), df.columns[1] if len(df.columns) > 1 else df.columns[0])

    try:
        top_5 = df.sort_values(quantity_col, ascending=False).head(5)

        # Select available columns
        display_cols = [sku_col, desc_col, quantity_col] if sku_col != desc_col else [sku_col, quantity_col]

        return {
            "type": "table",
            "title": f"Top 5 Items by {quantity_col}",
            "headers": display_cols,
            "rows": top_5[display_cols].values.tolist()
        }
    except Exception as e:
        return {"type": "text", "content": f"?? Error processing data: {str(e)}"}


# DEPRECATED: Legacy function - use tools in gpt5_tool_calling.py with agent_id instead
def sort_and_display(column, ascending=True, limit=10, display_type="table"):
    csv_path = getattr(current_app, "CURRENT_CSV_PATH", None)
    if not csv_path or not os.path.exists(csv_path):
        return {"type": "text", "content": "?? No CSV data loaded. Please select a report first."}

    df = pd.read_csv(csv_path)

    if column not in df.columns:
        return {"type": "text", "content": f"?? Column '{column}' not found in the data."}

    sorted_df = df.sort_values(column, ascending=ascending).head(limit)

    if display_type == "table":
        return {
            "type": "table",
            "title": f"Sorted by '{column}' ({'asc' if ascending else 'desc'})",
            "headers": list(sorted_df.columns),
            "rows": sorted_df.values.tolist()
        }
    elif display_type == "echart":
        return {
            "type": "echart",
            "title": f"Chart: {column}",
            "option": {
                "xAxis": {"type": "category", "data": sorted_df.iloc[:, 0].astype(str).tolist()},
                "yAxis": {"type": "value"},
                "series": [{
                    "type": "bar",
                    "data": sorted_df[column].tolist()
                }]
            }
        }
    else:
        return {"type": "text", "content": "Invalid display type."}


# Mapping action strings to functions
action_map = {
    "send_email": send_email,
    "push_abap": push_abap,
    "send_slack": send_slack_message,
    "generate_chart": generate_chart,
    "generate_top_quantity_table": generate_top_quantity_table,
    "sort_and_display": sort_and_display
}


# Given a user question and retrieved context, this function prompts the LLM
# to return a structured JSON response (e.g., text, table, chart).
# It optionally injects an action trigger if certain keywords are detected.
def organize_response_with_llm(question, context):
    """

    """
    try:
        summary_prompt = f"""
            Context:
            {context}

            User question:
            {question}

            Instructions:
            You are a structured response generator. Return a JSON object with this format:
            {{
                "response_type": "multi",
                "responses": [
                    {{ "type": "text", "content": "..." }},
                    {{ "type": "echart", "title": "...", "option": {{ ... }} }},
                    {{ "type": "table", "headers": [...], "rows": [[...], [...]] }}
                ]
            }}

            Rules:
            - Only include `type: echart` or `type: table` **if explicitly requested**.
            - Do NOT include any `action` responses - actions are handled separately.
            - Do NOT include JSX, HTML tags, or Markdown.
            - Valid JSON only - arrays, strings, numbers, objects.
            - For ranking/top queries with no tables, summarize as plain text.
            - Never return `"response_type": "error"`. Always try to return something useful.
        """

        try:
            response = llm.complete(summary_prompt)
            response_text = response.text
            print("\n Raw LLM output before JSON parse:\n", response_text)

            # Special override for "top available quantity" logic
            if "top" in question.lower() and "available quantity" in question.lower():
                print("[Detected a 'top by quantity' query - returning direct action]")
                return {
                    "response_type": "multi",
                    "responses": [
                        {
                            "type": "action",
                            "action": "generate_top_quantity_table",
                            "params": {}
                        }
                    ]
                }

            structured = json.loads(response_text)

        except json.JSONDecodeError as e:
            print("[organize] Failed to parse JSON:", e)
            return {
                "response_type": "multi",
                "responses": [
                    {
                        "type": "text",
                        "content": f"?? Failed to parse structured response: {e}"
                    }
                ]
            }

        # --- Action Detection ---
        user_lower = question.lower()
        triggers = ["send email", "email", "notify", "slack", "push abap", "generate code", "execute"]

        # if any(trigger in user_lower for trigger in triggers):
        #     print("[server.py] Action intent detected. Forwarding to /execute")
        #     action_result = forward_to_actions_execute(question)

        #     # Ensure action_result is a structured multi-response (from updated handle_actions)
        #     if isinstance(action_result, dict) and action_result.get("response_type") == "multi":
        #         structured["responses"].extend(action_result["responses"])
        #     else:
        #         structured["responses"].append({
        #             "type": "text",
        #             "content": str(action_result)
        #         })

        return structured

    except Exception as e:
        print("[server.py] Error during organize:", e)
        return {
            "response_type": "multi",
            "responses": [
                {
                    "type": "text",
                    "content": f"?? Failed to generate structured response: {str(e)}"
                }
            ]
        }


# Generates JSON array of actions based on user input
#  Calls handle_actions to process the output from the LLM
def forward_to_actions_execute(question):
    try:
        latest_context = get_latest_ai_response()

        prompt_template = PromptTemplate.from_template("""
        You are a helpful assistant that performs actions based on user input and context.
        Your job is to produce a JSON array of the correct command based on the user input

        User context: "{latest_context}"
        User input: "{user_input}"

        Respond ONLY with a JSON array.
        ...
        """)

        response = llm.complete(prompt_template.format(
            latest_context=latest_context,
            user_input=question
        ))

        response_text = response.text if hasattr(response, "text") else str(response)
        return handle_actions(response_text)

    except Exception as e:
        return f"?? Failed to process actions: {str(e)}"

# DEPRECATED: /set_prompt endpoint has been removed
# Context is now managed via agent_id passed to /user_query
# See /api/agents/{agent_id}/context for getting agent data


# DEPRECATED: Legacy endpoint - use /user_query with agent_id instead
@app.route('/query', methods=['POST'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def query():
    # This endpoint is deprecated and kept for backward compatibility only
    return jsonify({"error": "This endpoint is deprecated. Use /user_query with agent_id instead."}), 410


@app.route("/dashboard/add_tile", methods=["POST"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def add_dashboard_tile():
    try:
        data = request.get_json(force=True) or {}
        agent_label = data.get("agent_label")
        name = (data.get("name") or "").strip() or "Custom Tile"
        description = (data.get("description") or "").strip()
        query = (data.get("query") or "").strip()
        variables = (data.get("variables") or "").strip()

        if not agent_label:
            return jsonify({"error": "agent_label is required"}), 400
        if not query:
            return jsonify({"error": "query is required"}), 400

        dash_slug = _slugify_dash(agent_label)
        dashboards_dir = os.path.join(project_root, "frontend", "public", "dashboards")
        os.makedirs(dashboards_dir, exist_ok=True)
        csv_path = os.path.join(dashboards_dir, f"{dash_slug}.csv")

        def _file_ends_with_newline(path: str) -> bool:
            try:
                with open(path, "rb") as frb:
                    frb.seek(0, os.SEEK_END)
                    if frb.tell() == 0:
                        return True
                    frb.seek(-1, os.SEEK_END)
                    last = frb.read(1)
                    return last in (b"\n", b"\r")
            except Exception:
                return True

        header_line = "UUID,Name,Description,Variables,Query\n"
        if not os.path.exists(csv_path) or os.path.getsize(csv_path) == 0:
            with open(csv_path, "w", encoding="utf-8", newline="") as f:
                f.write(header_line)

        uid = str(uuid.uuid4()) 

        with open(csv_path, "a", encoding="utf-8", newline="") as f:
            if os.path.getsize(csv_path) > 0 and not _file_ends_with_newline(csv_path):
                f.write("\n")
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow([uid, name, description, variables, query])

        return jsonify({"message": "Tile added", "uuid": uid, "file": f"/dashboards/{dash_slug}.csv"}), 200

    except Exception as e:
        print("[/dashboard/add_tile] Error:", e)
        return jsonify({"error": str(e)}), 500


@app.route("/dashboard/delete_tile", methods=["POST"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def delete_dashboard_tile():
    try:
        data = request.get_json(force=True) or {}
        slug = (data.get("dashboard_slug") or "").strip()
        uuid_to_delete = data.get("uuid")
        idx = data.get("row_index")

        if not slug:
            return jsonify({"error": "dashboard_slug is required"}), 400

        dashboards_dir = os.path.join(project_root, "frontend", "public", "dashboards")
        csv_path = os.path.join(dashboards_dir, f"{slug}.csv")
        if not os.path.exists(csv_path):
            return jsonify({"error": f"Dashboard CSV not found: {csv_path}"}), 404

        import csv
        with open(csv_path, "r", encoding="utf-8", newline="") as f:
            reader = list(csv.DictReader(f))

        if uuid_to_delete:
            rows = [r for r in reader if r.get("UUID") != uuid_to_delete]
        elif idx is not None and 0 <= idx < len(reader):
            rows = [r for i, r in enumerate(reader) if i != idx]
        else:
            return jsonify({"error": "Either valid uuid or row_index is required"}), 400

        with open(csv_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["UUID", "Name", "Description", "Variables", "Query"])
            writer.writeheader()
            writer.writerows(rows)

        return jsonify({"message": "Tile deleted"}), 200

    except Exception as e:
        print("[/dashboard/delete_tile] Error:", e)
        return jsonify({"error": str(e)}), 500



@app.route("/dashboard/update_tile", methods=["POST"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def update_dashboard_tile():
    try:
        data = request.get_json(force=True) or {}
        slug = (data.get("dashboard_slug") or "").strip()
        idx  = data.get("row_index")
        uuid_param = data.get("uuid")

        name = (data.get("name") or "").strip()
        desc = (data.get("description") or "").strip()
        vars_ = (data.get("variables") or "").strip()
        query = (data.get("query") or "").strip()

        dashboards_dir = os.path.join(project_root, "frontend", "public", "dashboards")
        csv_path = os.path.join(dashboards_dir, f"{slug}.csv")
        if not os.path.exists(csv_path):
            return jsonify({"error": f"Dashboard CSV not found: {csv_path}"}), 404

        import csv
        with open(csv_path, "r", encoding="utf-8", newline="") as f:
            reader = list(csv.DictReader(f))

        if uuid_param:
            rows = []
            for r in reader:
                if r.get("UUID") == uuid_param:
                    rows.append({
                        "UUID": r.get("UUID"),
                        "Name": name,
                        "Description": desc,
                        "Variables": vars_,
                        "Query": query
                    })
                else:
                    rows.append(r)
        elif idx is not None and 0 <= idx < len(reader):
            rows = reader
            rows[idx] = {
                "UUID": rows[idx].get("UUID") or str(uuid.uuid4()),
                "Name": name,
                "Description": desc,
                "Variables": vars_,
                "Query": query
            }
        else:
            return jsonify({"error": "Either valid uuid or row_index is required"}), 400

        with open(csv_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["UUID", "Name", "Description", "Variables", "Query"])
            writer.writeheader()
            writer.writerows(rows)

        return jsonify({"message": "Tile updated"}), 200

    except Exception as e:
        print("[/dashboard/update_tile] Error:", e)
        return jsonify({"error": str(e)}), 500


@app.route("/common/add_prompt", methods=["POST"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def add_common_prompt():
    try:
        data = request.get_json(force=True)
        label = (data.get("label") or "").strip()
        prompt = (data.get("prompt") or "").strip()
        name = (data.get("name") or "").strip()
        workflow_file = (data.get("workflow_file") or "").strip()

        if not label:
            return jsonify({"error": "Missing label"}), 400
        if not prompt:
            return jsonify({"error": "Missing prompt"}), 400
        if not workflow_file:
            return jsonify({"error": "Missing workflow_file"}), 400

        full_path = os.path.join(project_root, "frontend", "public", workflow_file)
        if not os.path.exists(full_path):
            return jsonify({"error": f"Workflow file not found: {workflow_file}"}), 404

        # Ensure header exists
        if os.path.getsize(full_path) == 0:
            with open(full_path, "w", encoding="utf-8", newline="") as f:
                f.write("Task,Description\n")

        with open(full_path, "a", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([name or "Common Prompt", prompt, prompt])

        return jsonify({"message": "Prompt added", "file": workflow_file}), 200

    except Exception as e:
        print("[/common/add_prompt] Error:", e)
        return jsonify({"error": str(e)}), 500


@app.route("/common/delete_prompt", methods=["POST"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def delete_common_prompt():
    try:
        data = request.get_json(force=True)
        workflow_file = data.get("workflow_file")
        task = (data.get("task") or "").strip()

        if not workflow_file or not task:
            return jsonify({"error": "Missing workflow_file or task"}), 400

        full_path = os.path.join(project_root, "frontend", "public", workflow_file)
        if not os.path.exists(full_path):
            return jsonify({"error": f"Workflow file not found: {workflow_file}"}), 404

        # Read rows
        import csv
        with open(full_path, "r", encoding="utf-8") as f:
            rows = list(csv.reader(f))

        if not rows:
            return jsonify({"error": "CSV file is empty"}), 400

        headers = rows[0]
        remaining = [
            r for r in rows[1:]
            if len(r) < 2 or r[1].strip() != task
        ]

        with open(full_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            writer.writerows(remaining)

        return jsonify({"message": "Prompt deleted", "file": workflow_file}), 200

    except Exception as e:
        print("[/common/delete_prompt] Error:", e)
        return jsonify({"error": str(e)}), 500


def _summarize_dataframe_for_caqs(df):
    summary = []
    numeric_cols = []
    categorical_cols = []

    for col in df.columns[:12]:
        series = df[col]
        info = {
            "name": col,
            "dtype": str(series.dtype),
            "non_null": int(series.notna().sum()),
        }

        if pd.api.types.is_numeric_dtype(series):
            numeric_cols.append(col)
            stats = series.dropna()
            if not stats.empty:
                info["min"] = float(stats.min())
                info["max"] = float(stats.max())
                info["mean"] = float(stats.mean())
        else:
            categorical_cols.append(col)
            try:
                unique_values = series.dropna().astype(str).unique()
                if len(unique_values) > 0:
                    info["sample_values"] = [str(v)[:80] for v in unique_values[:5]]
            except Exception:
                pass

        summary.append(info)

    try:
        sample_rows = json.loads(
            df.head(5).where(pd.notnull(df), None).to_json(orient="records")
        )
    except Exception:
        sample_rows = df.head(5).fillna("").to_dict(orient="records")

    return summary, numeric_cols, categorical_cols, sample_rows


def _fallback_caq_specs(columns, numeric_cols, categorical_cols):
    specs = []
    clean_columns = [c for c in columns if c]

    if numeric_cols and categorical_cols:
        specs.append({
            "name": f"{numeric_cols[0]} by {categorical_cols[0]}",
            "prompt": (
                f"Show anomalies or trends in {numeric_cols[0]} when grouped by {categorical_cols[0]}. "
                f"Highlight significant segments driving overall change."
            ),
        })

    if numeric_cols:
        specs.append({
            "name": f"{numeric_cols[0]} Trend",
            "prompt": (
                f"How has {numeric_cols[0]} changed over time? Identify spikes or dips and describe the drivers."
            ),
        })

    if len(numeric_cols) >= 2:
        specs.append({
            "name": f"{numeric_cols[0]} vs {numeric_cols[1]}",
            "prompt": (
                f"Explore the relationship between {numeric_cols[0]} and {numeric_cols[1]}. "
                f"Are there correlations or outliers we should act on?"
            ),
        })

    if categorical_cols:
        specs.append({
            "name": f"{categorical_cols[0]} Mix",
            "prompt": (
                f"Which {categorical_cols[0]} segments are over- or under-performing? "
                f"Provide a ranked view with actionable insights."
            ),
        })

    if clean_columns:
        specs.append({
            "name": "Recent Exceptions",
            "prompt": (
                f"List any recent records that look unusual based on {clean_columns[:3]}. "
                f"Flag items that require follow-up."
            ),
        })

    return specs


def generate_auto_caqs(file_content_bytes, agent_id, category="General", *, report_id=None, report_title=None, max_questions=10, user_prompt: Optional[str] = None):
    """
    Generate auto-CAQs for a dataset and return CAQ model instances

    Args:
        file_content_bytes: CSV file content as bytes
        agent_id: Agent ID to attach CAQs to
        category: Category for organizing CAQs

    Returns:
        List of CAQ model instances (not yet committed to database)
    """
    import pandas as pd, json, io

    try:
        df = pd.read_csv(io.BytesIO(file_content_bytes), nrows=500)
    except Exception as exc:
        print(f"[generate_auto_caqs] Unable to parse CSV: {exc}")
        return []

    if df.empty:
        return []

    column_summary, numeric_cols, categorical_cols, sample_rows = _summarize_dataframe_for_caqs(df)
    dataset_context = {
        "report_title": report_title,
        "column_summary": column_summary,
        "sample_rows": sample_rows,
    }
    if user_prompt:
        dataset_context["user_prompt"] = user_prompt
    instructions = [
        "Return practical questions that help business users act on the dataset.",
        "Each question must explicitly reference at least one column name (verbatim).",
        "Blend descriptive, diagnostic, and prescriptive intent.",
        "Avoid generic questions like 'What is the summary?'.",
        "Focus on driving at least 5x productivity for the user with this data.",
    ]

    prompt = json.dumps({
        "task": f"Generate {max_questions} CAQs for the dataset below.",
        "dataset_overview": dataset_context,
        "instructions": instructions,
        "response_format": [
            {"name": "Question title", "prompt": "Full natural-language question referencing dataset columns and aligning with the provided user prompt if present."}
        ],
    })

    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[
            {"role": "system", "content": "You design CAQs for enterprise dashboards."},
            {"role": "user", "content": prompt},
        ],
    )
    content = resp.choices[0].message.content.strip()

    normalized_columns = [c.lower() for c in df.columns if isinstance(c, str)]

    def _prompt_mentions_column(text: str) -> bool:
        lower = (text or "").lower()
        return any(col in lower for col in normalized_columns)

    def _clean_content(raw: str) -> str:
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            if cleaned.lower().startswith("json"):
                cleaned = cleaned[4:]
        return cleaned.strip()

    def _parse_suggestions(raw: str) -> List[Dict[str, str]]:
        cleaned = _clean_content(raw)
        try:
            loaded = json.loads(cleaned)
            if isinstance(loaded, list):
                return loaded
            if isinstance(loaded, dict) and "caqs" in loaded and isinstance(loaded["caqs"], list):
                return loaded["caqs"]
        except Exception:
            pass
        # Fallback: parse numbered/bulleted lists
        suggestions = []
        for line in cleaned.splitlines():
            line = line.strip(" -*\t")
            if not line:
                continue
            if line and any(line.startswith(f"{n}.") for n in range(1, max_questions + 5)):
                line = line.split(".", 1)[1].strip() or line
            suggestions.append({"name": "", "prompt": line})
        return suggestions

    def _make_title(raw_title: str, prompt_text: str) -> str:
        """
        Prefer a provided title if it differs from the prompt; otherwise derive a concise title (<=6 words).
        """
        if raw_title:
            cleaned = raw_title.strip()
            if cleaned and cleaned.lower() != (prompt_text or "").strip().lower():
                return cleaned[:120]
        text = (prompt_text or "").strip().rstrip("?")
        if not text:
            return "CAQ"
        words = text.split()
        derived = " ".join(words[:6])
        return (derived[:120] + ("..." if len(derived) > 120 else "")).strip() or "CAQ"

    caqs: List[CAQ] = []
    try:
        suggestions = _parse_suggestions(content)
        for i, suggestion in enumerate(suggestions[: max_questions * 3]):
            text = (suggestion.get("prompt") or suggestion.get("Question title") or suggestion.get("question") or suggestion.get("name") or "").strip()
            title = _make_title(
                (suggestion.get("name") or suggestion.get("Question title") or "").strip(),
                text,
            )
            if not text or not _prompt_mentions_column(text):
                continue
            caqs.append(
                CAQ(
                    agent_id=agent_id,
                    report_id=report_id,
                    name=title,
                    prompt=text,
                    category=category,
                    order_index=len(caqs),
                )
            )
            if len(caqs) >= max_questions:
                break
    except Exception as e:
        print(f"?? Failed to parse CAQs, raw output: {content}, error: {e}")

    if len(caqs) < max_questions:
        fallback_specs = _fallback_caq_specs(df.columns.tolist(), numeric_cols, categorical_cols)
        for spec in fallback_specs:
            if len(caqs) >= max_questions:
                break
            caqs.append(
                CAQ(
                    agent_id=agent_id,
                    report_id=report_id,
                    name=spec["name"],
                    prompt=spec["prompt"],
                    category=category,
                    order_index=len(caqs),
                )
            )

    return caqs


def generate_auto_tiles(
    file_content_bytes,
    agent_id,
    tab_number=0,
    tab_name="Overview",
    max_tiles=AUTO_TILE_DEFAULT_COUNT,
    user_prompt: Optional[str] = None,
):
    """
    Generate auto-tiles for a dataset and return DashboardTileV2 model instances

    Args:
        file_content_bytes: CSV file content as bytes
        agent_id: Agent ID to attach tiles to
        tab_number: Tab number for organizing tiles
        tab_name: Tab name for organizing tiles
        max_tiles: Requested number of tiles (will be clamped to safe bounds)

    Returns:
        List of DashboardTileV2 model instances (not yet committed to database)
    """
    import pandas as pd, io

    df = pd.read_csv(io.BytesIO(file_content_bytes), nrows=500)
    if df.empty:
        return []

    df = df.dropna(axis=1, how='all')
    preview = df.head(200)

    def _format_column_name(col: str) -> str:
        cleaned = re.sub(r"[_\s]+", " ", str(col)).strip()
        return cleaned.title() if cleaned else str(col)

    def _col_identifier(col: str) -> str:
        return f"\"{col}\""

    numeric_cols = [
        col for col in preview.columns
        if pd.api.types.is_numeric_dtype(preview[col])
    ]

    categorical_cols = []
    for col in preview.columns:
        series = preview[col]
        if col in numeric_cols:
            continue
        if pd.api.types.is_bool_dtype(series):
            categorical_cols.append(col)
            continue
        if pd.api.types.is_categorical_dtype(series):
            categorical_cols.append(col)
            continue
        if pd.api.types.is_object_dtype(series):
            unique_values = series.dropna().unique()
            if 1 < len(unique_values) <= 25:
                categorical_cols.append(col)

    date_cols = []
    for col in preview.columns:
        series = preview[col]
        if pd.api.types.is_datetime64_any_dtype(series):
            date_cols.append(col)
            continue
        if pd.api.types.is_object_dtype(series):
            sample = series.dropna().head(20)
            if not sample.empty:
                parsed = pd.to_datetime(sample, errors='coerce', utc=True)
                if parsed.notna().sum() >= max(3, int(len(sample) * 0.3)):
                    date_cols.append(col)

    candidates = []

    executive_note = "Frame insights for senior decision makers; prefer chart-ready outputs (tables acceptable if charts not feasible)."
    prompt_context = f" Tailor to: {user_prompt}" if user_prompt else ""

    if numeric_cols and categorical_cols:
        metric = numeric_cols[0]
        dimension = categorical_cols[0]
        candidates.append({
            "name": f"{_format_column_name(metric)} by {_format_column_name(dimension)}",
            "query": (
                f"Create a summary of total {_col_identifier(metric)} grouped by "
                f"{_col_identifier(dimension)}. Return a table with the top 10 "
                f"{_format_column_name(dimension)} values sorted by the total "
                f"{_format_column_name(metric)} descending, and include a chart-ready structure. "
                f"{executive_note}{prompt_context}"
            )
        })

    if numeric_cols and date_cols:
        metric = numeric_cols[0]
        date_column = date_cols[0]
        candidates.append({
            "name": f"{_format_column_name(metric)} Trend",
            "query": (
                f"Show the trend of {_col_identifier(metric)} over {_col_identifier(date_column)}. "
                "Aggregate by month, provide totals per period, and return both a table and a line chart friendly payload. "
                f"{executive_note}{prompt_context}"
            )
        })

    if len(categorical_cols) >= 2:
        dim_a, dim_b = categorical_cols[:2]
        candidates.append({
            "name": f"{_format_column_name(dim_a)} vs {_format_column_name(dim_b)}",
            "query": (
                f"Provide a crosstab view counting records for each combination of "
                f"{_col_identifier(dim_a)} and {_col_identifier(dim_b)}. Return a table and highlight the dominant categories. "
                f"{executive_note}{prompt_context}"
            )
        })
        # Swap order to create a second perspective
        candidates.append({
            "name": f"{_format_column_name(dim_b)} vs {_format_column_name(dim_a)}",
            "query": (
                f"Provide a crosstab view counting records for each combination of "
                f"{_col_identifier(dim_b)} and {_col_identifier(dim_a)}. Return a table and highlight the dominant categories. "
                f"{executive_note}{prompt_context}"
            )
        })

    if len(numeric_cols) >= 2:
        metric_a, metric_b = numeric_cols[:2]
        candidates.append({
            "name": f"{_format_column_name(metric_a)} vs {_format_column_name(metric_b)}",
            "query": (
                f"Compare {_col_identifier(metric_a)} and {_col_identifier(metric_b)}. "
                "Return summary statistics (mean, min, max) and highlight any correlation or notable differences. "
                f"{executive_note}{prompt_context}"
            )
        })

    key_columns = preview.columns.tolist()[:5]
    formatted_cols = ", ".join(_col_identifier(col) for col in key_columns)
    if not candidates:
        candidates.append({
            "name": "Recent Records Snapshot",
            "query": (
                "Show the 10 most recent records available in the dataset including the columns "
                f"{formatted_cols}. If there is a date column, sort by it descending. "
                f"{executive_note}{prompt_context}"
            )
        })

    # Additional candidate generation to reach requested count
    all_cols = preview.columns.tolist()
    col_cycles = (all_cols * 3)[: max_tiles * 2]
    for idx, col in enumerate(col_cycles):
        if len(candidates) >= max_tiles * 2:
            break
        formatted = _format_column_name(col)
        ident = _col_identifier(col)
        if col in numeric_cols:
            candidates.append({
                "name": f"Top {formatted} by {formatted_cols.split(',')[0] if formatted_cols else formatted}",
                "query": (
                    f"Rank the top 10 records by {ident}. Return a table with {ident} plus key dimensions "
                    f"{formatted_cols if formatted_cols else ident}, and include summary stats (mean, median, min, max). "
                    f"{executive_note}{prompt_context}"
                )
            })
            if date_cols:
                dc = date_cols[0]
                candidates.append({
                    "name": f"{formatted} Monthly Trend",
                    "query": (
                        f"Provide a monthly trend of {ident} over {_col_identifier(dc)}. Include totals and averages per month "
                        f"and return chart-ready data. {executive_note}{prompt_context}"
                    )
                })
        else:
            candidates.append({
                "name": f"Top {formatted} Breakdown",
                "query": (
                    f"List the top 10 values for {ident} with counts and percentages. Include a table and chart-ready payload. "
                    f"{executive_note}{prompt_context}"
                )
            })
            if numeric_cols:
                metric = numeric_cols[0]
                candidates.append({
                    "name": f"{formatted} impact on {_format_column_name(metric)}",
                    "query": (
                        f"Show average {_col_identifier(metric)} by {ident}. Highlight top/bottom performers and unusual values. "
                        f"{executive_note}{prompt_context}"
                    )
                })

    tile_limit = _parse_int_field(
        max_tiles,
        default=AUTO_TILE_DEFAULT_COUNT,
        minimum=1,
        maximum=AUTO_TILE_MAX_COUNT,
    )

    tiles = []
    for order_index, spec in enumerate(candidates[:tile_limit]):
        tile = DashboardTileV2(
            agent_id=agent_id,
            name=spec.get("name", "Dashboard Tile"),
            description="Auto-generated",
            query_text=spec.get("query", ""),
            query_type='natural',
            tab_number=tab_number,
            tab_name=tab_name,
            group_number=0,
            order_index=order_index
        )
        tiles.append(tile)

    return tiles

@app.route("/ingest_and_register", methods=["POST"])
def ingest_and_register():
    """
    UPDATED: Phase 1 ingestion using Agent, Report, AgentReport models + pgvector

    Creates a NEW main agent per upload (level 0) and a sub-agent per file (level 1) while
    leveraging S3/local storage + pgvector, auto CAQs/tiles, and optional CAQ/tile CSV imports.
    """
    try:
        # Use current session user if present (no extra prompt)
        _builder_user = get_current_user()

        from s3_utils import upload_bytes_to_s3, save_bytes_to_local_storage, S3_BUCKET
        from pgvector_store import get_db_connection, store_documents
        from datetime import datetime
        import hashlib
        import io

        agent_label = (request.form.get("agent_label") or "").strip()
        report_description = request.form.get("report_description", "").strip()
        user_prompt = request.form.get("user_prompt", "").strip()
        home_tab_input = request.form.get("home_tab")
        tab_order_input = request.form.get("home_tab_order")
        agent_order_input = request.form.get("home_tab_agent_order")

        # Optional CSV uploads for CAQs and dashboard tiles
        caq_csv_upload = (
            request.files.get("caq_csv")
            or request.files.get("caq_file")
            or request.files.get("custom_caq_file")
        )
        tile_csv_upload = (
            request.files.get("tile_csv")
            or request.files.get("dashboard_tile_csv")
            or request.files.get("dashboard_tile_file")
        )
        caq_csv_bytes = caq_csv_upload.read() if caq_csv_upload else None
        tile_csv_bytes = tile_csv_upload.read() if tile_csv_upload else None
        caq_csv_label = getattr(caq_csv_upload, "filename", None)
        tile_csv_label = getattr(tile_csv_upload, "filename", None)

        auto_caq_requested = AUTO_GENERATE_CAQ_ENABLED and (
            request.form.get("autoCAQ") in ["true", "True", "1", "yes"]
        )
        auto_dashboard_requested = AUTO_GENERATE_TILES_ENABLED and (
            request.form.get("autoDashboard") in ["true", "True", "1", "yes"]
        )
        auto_caq = auto_caq_requested and not caq_csv_bytes
        auto_dashboard = auto_dashboard_requested and not tile_csv_bytes
        requested_tile_target = _parse_int_field(
            request.form.get("dashboard_tile_count"),
            default=AUTO_TILE_DEFAULT_COUNT,
            minimum=0,
            maximum=AUTO_TILE_MAX_COUNT,
        )

        data_files = request.files.getlist("data_file")

        # --- Validation ---
        if not agent_label:
            print("?? ingest_and_register: agent_label missing or blank")
            return jsonify({"error": "agent_label is required"}), 400

        if not data_files:
            print("?? ingest_and_register: no data_file provided")
            return jsonify({"error": "at least one data_file is required"}), 400

        print(
            f"[ingest] Starting hierarchical ingestion for agent_label='{agent_label}', "
            f"autoCAQ={auto_caq_requested} (customUpload={bool(caq_csv_bytes)}), "
            f"autoDashboard={auto_dashboard_requested} (customUpload={bool(tile_csv_bytes)}), "
            f"autoDashboardTiles={requested_tile_target}, {len(data_files)} file(s)"
        )

        # --- PHASE 1: Always create a NEW main agent (level=0) for AgentBuilder uploads ---
        agent = Agent(
            name=agent_label,
            label=agent_label.lower().replace(" ", "-"),
            icon="FileChartColumn",
            description=report_description or user_prompt,
            system_prompt=user_prompt if user_prompt else f"You are a helpful assistant specialized in {agent_label} data analysis.",
            level=0,
            parent_agent_id=None,
        )
        db.session.add(agent)
        db.session.commit()
        db.session.flush()
        created_new_agent = True
        print(f"[ingest] ✅ Created NEW main Agent: id={agent.id}, name='{agent.name}', label='{agent.label}', level={agent.level}")

        # Immediate verification that agent was created
        verification = Agent.query.get(agent.id)
        if verification:
            print(f"[ingest] ✅ VERIFICATION: Agent id={agent.id} exists in database")
        else:
            print(f"[ingest] ❌ VERIFICATION FAILED: Agent id={agent.id} NOT found in database!")

        tab_order_value: Optional[int] = None
        agent_order_value: Optional[int] = None
        try:
            if tab_order_input is not None:
                tab_order_value = int(tab_order_input)
        except (TypeError, ValueError):
            tab_order_value = None
        try:
            if agent_order_input is not None:
                agent_order_value = int(agent_order_input)
        except (TypeError, ValueError):
            agent_order_value = None

        upsert_agent_home_tab(agent, home_tab_input, tab_order_value, agent_order_value)
        db.session.commit()

        # Ensure creator (and demo P3 user) access is granted to new agents
        if created_new_agent:
            tags_to_assign = set()

            if _builder_user and _builder_user.role != "admin":
                builder_tags = [
                    (tag or "").strip().lower()
                    for tag in (_builder_user.access_tags or [])
                    if (tag or "").strip()
                ]
                if _builder_user.has_builder_privileges() and AGENT_BUILDER_ACCESS_TAG not in builder_tags:
                    builder_tags.append(AGENT_BUILDER_ACCESS_TAG)
                # If user has no tags, fall back to a user-specific tag based on email
                if not builder_tags and _builder_user.email:
                    email_tag = f"user:{_builder_user.email.strip().lower()}"
                    builder_tags.append(email_tag)
                    # Persist this tag on the user so access checks pass
                    normalized = {
                        (tag or "").strip().lower()
                        for tag in (_builder_user.access_tags or [])
                        if (tag or "").strip()
                    }
                    if email_tag not in normalized:
                        normalized.add(email_tag)
                        _builder_user.access_tags = sorted(normalized)
                        db.session.add(_builder_user)
                        db.session.commit()
                tags_to_assign.update(builder_tags)

            p3_demo_tag = (os.getenv('DEMO_P3_ACCESS_TAG') or 'p3_demo').strip().lower()
            if p3_demo_tag:
                tags_to_assign.add(p3_demo_tag)

            if tags_to_assign:
                _replace_agent_role_assignments(agent.id, sorted(tags_to_assign), auto_commit=True)

        created_reports = []
        all_file_payloads: List[Dict[str, Any]] = []  # Store file contents + metadata for later processing
        sub_agent_ids: List[int] = []

        # --- Process each uploaded file ---
        for display_order, data_file in enumerate(data_files):
            filename = secure_filename(data_file.filename)
            if not filename:
                continue

            report_title = prettify_filename(filename)

            # Read file content into memory
            file_content = data_file.read()
            pending_payload = {
                "filename": filename,
                "original_filename": data_file.filename,
                "content": file_content,
                "report_id": None,
                "report_title": report_title,
                "order_index": display_order,
            }

            # Calculate file hash for deduplication
            file_hash = hashlib.sha256(file_content).hexdigest()

            # --- Create SUB-AGENT (level=1) for this file ---
            sub_agent_name = report_title or filename
            sub_agent_label = sub_agent_name.lower().replace(" ", "-")
            sub_agent = Agent(
                name=sub_agent_name,
                label=sub_agent_label,
                icon="FileSpreadsheet",
                description=report_description or f"Dataset for {sub_agent_name}",
                system_prompt=user_prompt if user_prompt else f"You are a helpful assistant specialized in {sub_agent_name} data analysis.",
                level=1,
                parent_agent_id=agent.id,
            )
            db.session.add(sub_agent)
            db.session.commit()
            db.session.flush()
            sub_agent_ids.append(sub_agent.id)
            pending_payload["agent_id"] = sub_agent.id

            print(f"[ingest] Processing file '{filename}' with sub-agent id={sub_agent.id} ({len(file_content)} bytes)")

            # --- PHASE 1: Upload to storage (S3 preferred, local fallback) ---
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            s3_key = f"reports/{sub_agent.label}/{timestamp}_{filename}"
            report_bucket = S3_BUCKET

            try:
                print(f"[ingest] ?? Attempting S3 upload: bucket={S3_BUCKET}, key={s3_key}")
                upload_result = upload_bytes_to_s3(
                    file_content=file_content,
                    s3_key=s3_key,
                    bucket=S3_BUCKET,
                    content_type='text/csv',
                    metadata={
                        'agent': sub_agent.label,
                        'original_filename': filename
                    }
                )

                if not upload_result.get('success'):
                    raise RuntimeError(upload_result.get('error', 'Unknown S3 error'))

                print(f"[ingest] ? S3 upload successful: s3://{S3_BUCKET}/{s3_key} ({len(file_content)} bytes)")

            except Exception as e:
                error_msg = str(e)
                print(f"[ingest] ? S3 upload failed for {filename}: {error_msg}")
                print(f"[ingest] ?? Falling back to local storage for {filename}")

                local_result = save_bytes_to_local_storage(file_content, s3_key)
                if not local_result.get('success'):
                    print(f"[ingest] ? Local storage fallback failed for {filename}: {local_result.get('error')}")
                    print(f"[ingest] ?? Skipping this file - report will NOT be created")
                    continue

                report_bucket = 'local'
                print(f"[ingest] ? Stored {filename} locally at key '{s3_key}'")

            # Keep a backend-local copy so previews and /reports downloads work without S3.
            _persist_report_local_copy(
                file_content,
                preferred_name=filename,
                s3_key=s3_key,
                overwrite=True,
            )

            # --- PHASE 1: Create Report record ---
            # Get column info
            try:
                df = pd.read_csv(io.BytesIO(file_content))
                row_count = len(df)
                column_count = len(df.columns)
                columns_info = {
                    'columns': df.columns.tolist(),
                    'dtypes': {col: str(dtype) for col, dtype in df.dtypes.items()}
                }
            except Exception as e:
                print(f"[ingest] ?? Failed to parse CSV {filename}: {e}")
                row_count = 0
                column_count = 0
                columns_info = {}

            # Create vector collection name
            vector_collection_name = f"agent_{sub_agent.id}_report_{report_title.lower().replace(' ', '_')}"

            report = Report(
                title=report_title,
                original_filename=filename,
                s3_key=s3_key,
                s3_bucket=report_bucket,
                description=report_description,
                icon="FileSpreadsheet",
                row_count=row_count,
                column_count=column_count,
                columns=columns_info,
                vector_collection_name=vector_collection_name,
                file_size_bytes=len(file_content),
                file_hash=file_hash
            )
            db.session.add(report)
            db.session.commit()
            print(f"[ingest] ? Created Report id={report.id} title='{report.title}' for sub-agent {sub_agent.id}")

            # --- PHASE 1: Link Agent to Report ---
            agent_report = AgentReport(
                agent_id=sub_agent.id,
                report_id=report.id,
                display_order=display_order
            )
            db.session.add(agent_report)
            db.session.commit()
            print(f"[ingest] ? Linked sub-agent {sub_agent.id} to Report {report.id}")

            # --- PHASE 1: Create pgvector embeddings ---
            try:
                # Generate document chunks using existing ingestion logic
                documents = ingest_tabular_as_documents_from_bytes(file_content, group_size=3)

                # Connect to pgvector
                conn = get_db_connection()

                # Store documents in pgvector
                doc_list = []
                for doc in documents:
                    doc_dict = {
                        'content': doc.text,
                        'metadata': doc.metadata or {}
                    }
                    doc_list.append(doc_dict)

                if doc_list:
                    stored_count = store_documents(
                        conn,
                        doc_list,
                        collection_name=vector_collection_name,
                        doc_type='chunk'
                    )
                    print(f"[ingest] ? Stored {stored_count} document chunks in pgvector collection '{vector_collection_name}'")

                conn.close()

            except Exception as e:
                print(f"[ingest] ?? pgvector storage failed for {filename}: {e}")
                import traceback
                traceback.print_exc()

            created_reports.append(report.to_dict())
            pending_payload["report_id"] = report.id
            all_file_payloads.append(pending_payload)

        report_lookup = _build_report_lookup(all_file_payloads) if all_file_payloads else {}
        auto_caq_generated = 0
        auto_tile_generated = 0
        custom_caq_count = 0
        custom_tile_count = 0

        # --- PHASE 1: Generate Auto-CAQs (per file + agent overview) ---
        if auto_caq and all_file_payloads:
            try:
                generated = 0
                for payload in all_file_payloads:
                    caqs = generate_auto_caqs(
                        payload["content"],
                        payload.get("agent_id") or agent.id,
                        category=payload.get("report_title") or "General",
                        report_id=payload.get("report_id"),
                        report_title=payload.get("report_title"),
                        max_questions=10,
                        user_prompt=user_prompt,
                    )
                    for caq in caqs:
                        db.session.add(caq)
                        generated += 1

                db.session.commit()
                print(f"[ingest] ? Generated {generated} auto-CAQs for {len(all_file_payloads)} sub-agents")
                auto_caq_generated = generated
            except Exception as e:
                print(f"[ingest] ?? Auto-CAQ generation failed: {e}")
                import traceback
                traceback.print_exc()

        # --- PHASE 1: Generate Auto-Tiles (agent-level) ---
        if auto_dashboard and requested_tile_target > 0 and all_file_payloads:
            try:
                # Generate tiles across all uploaded reports, respecting the requested total
                tiles: List[DashboardTileV2] = []
                for idx, payload in enumerate(all_file_payloads):
                    if len(tiles) >= requested_tile_target:
                        break
                    remaining = requested_tile_target - len(tiles)
                    file_content = payload.get("content")
                    if not file_content:
                        continue
                    tab_label = payload.get("report_title") or "Overview"
                    new_tiles = generate_auto_tiles(
                        file_content,
                        agent.id,
                        tab_number=idx,
                        tab_name=tab_label,
                        max_tiles=remaining,
                        user_prompt=user_prompt,
                    )
                    tiles.extend(new_tiles)
                for tile in tiles:
                    db.session.add(tile)
                db.session.commit()
                print(
                    f"[ingest] ? Generated {len(tiles)} auto-tiles for agent '{agent.name}' "
                    f"(target={requested_tile_target}, reports_used={len(all_file_payloads)})"
                )
                auto_tile_generated = len(tiles)
            except Exception as e:
                print(f"[ingest] ?? Auto-Tiles generation failed: {e}")
                import traceback
                traceback.print_exc()

        # --- PHASE 1: Add custom CAQs or tiles if CSVs were provided ---
        if caq_csv_bytes:
            try:
                caqs_from_csv = load_custom_caqs_from_csv(
                    caq_csv_bytes,
                    agent.id,
                    report_lookup,
                    filename=caq_csv_label,
                )
                for caq in caqs_from_csv:
                    db.session.add(caq)
                db.session.commit()
                custom_caq_count = len(caqs_from_csv)
                print(f"[ingest] ? Imported {custom_caq_count} CAQs from '{caq_csv_label or 'upload'}'")
            except ValueError as exc:
                db.session.rollback()
                return jsonify({"error": str(exc)}), 400

        if tile_csv_bytes:
            try:
                tiles_from_csv = load_custom_tiles_from_csv(
                    tile_csv_bytes,
                    agent.id,
                    filename=tile_csv_label,
                )
                for tile in tiles_from_csv:
                    db.session.add(tile)
                db.session.commit()
                custom_tile_count = len(tiles_from_csv)
                print(f"[ingest] ? Imported {custom_tile_count} dashboard tiles from '{tile_csv_label or 'upload'}'")
            except ValueError as exc:
                db.session.rollback()
                return jsonify({"error": str(exc)}), 400

        # --- FINAL VERIFICATION ---
        print(f"\n{'='*60}")
        print(f"[ingest] ?? INGESTION COMPLETE")
        print(f"[ingest] Agent: id={agent.id}, name='{agent.name}', label='{agent.label}'")
        print(f"[ingest] Reports created: {len(created_reports)}")
        print(
            f"[ingest] CAQs summary: auto_generated={auto_caq_generated}, "
            f"uploaded={custom_caq_count}"
        )
        print(
            f"[ingest] Tiles summary: auto_generated={auto_tile_generated}, "
            f"uploaded={custom_tile_count}"
        )

        # Verify agent exists in database
        final_verification = Agent.query.get(agent.id)
        if final_verification:
            print(f"[ingest] ? FINAL CHECK: Agent id={agent.id} confirmed in database")
            print(f"[ingest] ? Agent level={final_verification.level} (should be 0 for main agents)")
        else:
            print(f"[ingest] ? FINAL CHECK FAILED: Agent id={agent.id} NOT in database!")

        # Check if agent has reports (via sub-agents)
        agent_report_count = len(created_reports)
        print(f"[ingest] ?? AgentReport links (via sub-agents): {agent_report_count}")

        print(f"{'='*60}\n")

        assignment = agent.home_tab_assignment

        return jsonify({
            "message": f"✅ Phase 1 ingestion complete: {len(created_reports)} reports for agent '{agent.name}'",
            "agent_id": agent.id,
            "agent_label": agent.label,
            "home_tab": normalize_home_tab(assignment.tab_name if assignment else None),
            "reports": created_reports,
            "sub_agent_ids": sub_agent_ids,
            "num_sub_agents": len(sub_agent_ids)
        }), 200

    except Exception as e:
        import traceback
        print("\n" + "="*60)
        print(f"?? INGESTION ERROR")
        print("="*60)
        traceback.print_exc()
        print("="*60 + "\n")
        return jsonify({"error": str(e), "message": "Ingestion failed"}), 500


# ===== NEW DATABASE-BACKED API ENDPOINTS =====

@app.route("/api/sidebar", methods=["GET"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def get_sidebar_data():
    """Get sidebar configuration from database."""
    try:
        categories = AgentCategory.query.all()
        sidebar_data = [category.to_dict() for category in categories]
        return jsonify(sidebar_data), 200
    except Exception as e:
        print(f"[/api/sidebar] Error: {e}")
        return jsonify({"error": str(e)}), 500

@app.route("/api/sidebar/categories", methods=["POST"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def create_category():
    """Create a new agent category."""
    try:
        data = request.get_json(force=True) or {}

        category = AgentCategory(
            label=data.get('label', ''),
            icon=data.get('icon', ''),
            description=data.get('description', '')
        )

        db.session.add(category)
        db.session.commit()

        return jsonify({"message": "Category created", "category": category.to_dict()}), 201
    except Exception as e:
        print(f"[/api/sidebar/categories] Error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/sidebar/categories/<int:category_id>", methods=["PUT"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def update_category(category_id):
    """Update an existing agent category's label/description."""
    try:
        category = AgentCategory.query.get(category_id)
        if not category:
            return jsonify({"error": "Category not found"}), 404

        data = request.get_json(force=True) or {}
        if "label" in data:
            category.label = data["label"].strip()
        if "description" in data:
            category.description = data["description"].strip()
        if "icon" in data:
            category.icon = data["icon"].strip()

        db.session.commit()
        return jsonify({"message": "Category updated", "category": category.to_dict()}), 200
    except Exception as e:
        print(f"[/api/sidebar/categories/{category_id}] Update error:", e)
        return jsonify({"error": str(e)}), 500


@app.route("/api/sidebar/categories/<int:category_id>/items", methods=["POST"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def create_agent_item(category_id):
    """Create a new agent item under a category."""
    try:
        data = request.get_json(force=True) or {}

        # Check if category exists
        category = AgentCategory.query.get(category_id)
        if not category:
            return jsonify({"error": "Category not found"}), 404

        item = AgentItem(
            category_id=category_id,
            title=data.get('title', ''),
            path=data.get('path', ''),
            file=data.get('file', ''),
            description=data.get('description', ''),
            icon=data.get('icon', '')
        )

        db.session.add(item)
        db.session.commit()

        return jsonify({"message": "Item created", "item": item.to_dict()}), 201
    except Exception as e:
        print(f"[/api/sidebar/categories/{category_id}/items] Error: {e}")
        return jsonify({"error": str(e)}), 500

@app.route("/api/sidebar/items/<int:item_id>", methods=["DELETE"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def delete_agent_item(item_id):
    """
    LEGACY: Delete a single report (AgentItem) and its files/store.

    NOTE: This endpoint is for legacy AgentItem model only.
    Phase 1 agents use different deletion logic (see sql_generation/routes.py).
    """
    try:
        item = AgentItem.query.get(item_id)
        if not item:
            return jsonify({"error": "Report not found"}), 404

        # Remove report file
        if item.file:
            report_path = os.path.join(project_root, "frontend", "public", item.file.lstrip("/"))
            if os.path.exists(report_path):
                try:
                    os.remove(report_path)
                    print(f"[delete_item] Removed report file {report_path}")
                except Exception as e:
                    print(f"[delete_item] ? Failed to remove report file {report_path}: {e}")

        # DEPRECATED: Phase 1 uses S3 and pgvector instead of local stores/
        # Remove store folder (legacy filesystem vector stores)
        # if item.path:
        #     store_path = os.path.join(project_root, item.path)
        #     if os.path.exists(store_path):
        #         try:
        #             import shutil
        #             shutil.rmtree(store_path)
        #             print(f"[delete_item] Removed store {store_path}")
        #         except Exception as e:
        #             print(f"[delete_item] ? Failed to remove store {store_path}: {e}")

        # Remove workflow file (based on CSV name)
        if item.file:
            base = os.path.splitext(os.path.basename(item.file))[0]
            workflow_path = os.path.join(project_root, "frontend", "public", "workflows", f"{base.lower()}.csv")
            if os.path.exists(workflow_path):
                try:
                    os.remove(workflow_path)
                    print(f"[delete_item] Removed workflow {workflow_path}")
                except Exception as e:
                    print(f"[delete_item] ? Failed to remove workflow {workflow_path}: {e}")

        db.session.delete(item)
        db.session.commit()

        return jsonify({"message": f"Report '{item.title}' deleted"}), 200

    except Exception as e:
        print(f"[/api/sidebar/items/{item_id}] Delete error:", e)
        return jsonify({"error": str(e)}), 500

@app.route("/api/sidebar/categories/<int:category_id>", methods=["DELETE"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def delete_category(category_id):
    """
    LEGACY: Delete an agent category, its items, tiles, prompts, and associated files/stores.

    NOTE: This endpoint is for legacy AgentCategory model only.
    Phase 1 agents use different deletion logic (see sql_generation/routes.py).
    """
    try:
        category = AgentCategory.query.get(category_id)
        if not category:
            return jsonify({"error": "Category not found"}), 404

        agent_label = category.label

        # --- Delete associated dashboard tiles ---
        db.session.query(DashboardTile).filter(DashboardTile.agent_label == agent_label).delete()

        # --- Delete associated common prompts ---
        db.session.query(CommonPrompt).filter(CommonPrompt.agent_label == agent_label).delete()

        # --- Delete report + workflow files for each item ---
        reports_dir = os.path.join(project_root, "frontend", "public", "reports")
        workflows_dir = os.path.join(project_root, "frontend", "public", "workflows")

        for item in category.items:
            # Remove report file
            if item.file:
                report_path = os.path.join(project_root, "frontend", "public", item.file.lstrip("/"))
                if os.path.exists(report_path):
                    try:
                        os.remove(report_path)
                        print(f"[delete_category] Removed report file {report_path}")
                    except Exception as e:
                        print(f"[delete_category] ?? Failed to remove report file {report_path}: {e}")

            # Remove workflow file (CSV with same base name)
            if item.file:
                base = os.path.splitext(os.path.basename(item.file))[0]
                workflow_path = os.path.join(workflows_dir, f"{base.lower()}.csv")
                if os.path.exists(workflow_path):
                    try:
                        os.remove(workflow_path)
                        print(f"[delete_category] Removed workflow {workflow_path}")
                    except Exception as e:
                        print(f"[delete_category] ?? Failed to remove workflow {workflow_path}: {e}")

            # DEPRECATED: Phase 1 uses S3 and pgvector instead of local stores/
            # Remove store folder (legacy filesystem vector stores)
            # if item.path:
            #     store_path = os.path.join(project_root, item.path)
            #     if os.path.exists(store_path):
            #         try:
            #             import shutil
            #             shutil.rmtree(store_path)
            #             print(f"[delete_category] Removed store {store_path}")
            #         except Exception as e:
            #             print(f"[delete_category] ?? Failed to remove store {store_path}: {e}")

        # --- Delete category itself (cascades AgentItems) ---
        db.session.delete(category)
        db.session.commit()

        return jsonify({"message": f"Agent '{agent_label}' and all traces deleted"}), 200

    except Exception as e:
        print(f"[/api/sidebar/categories/{category_id}] Delete error:", e)
        return jsonify({"error": str(e)}), 500

# ===== DASHBOARD TILES DATABASE ENDPOINTS =====

@app.route("/api/dashboard/tiles", methods=["GET"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def get_dashboard_tiles():
    """Get dashboard tiles from database."""
    try:
        agent_label = request.args.get('agent_label')
        if agent_label:
            tiles = db.session.query(DashboardTile).filter_by(agent_label=agent_label).all()
        else:
            tiles = db.session.query(DashboardTile).all()

        return jsonify([tile.to_dict() for tile in tiles]), 200
    except Exception as e:
        print(f"[/api/dashboard/tiles] Error: {e}")
        return jsonify({"error": str(e)}), 500

@app.route("/api/dashboard/tiles", methods=["POST"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def create_dashboard_tile():
    """Create a new dashboard tile in database."""
    try:
        data = request.get_json(force=True) or {}

        agent_label = data.get("agent_label")
        name = (data.get("name") or "").strip() or "Custom Tile"
        description = (data.get("description") or "").strip()
        query = (data.get("query") or "").strip()
        variables = (data.get("variables") or "").strip()

        if not agent_label:
            return jsonify({"error": "agent_label is required"}), 400
        if not query:
            return jsonify({"error": "query is required"}), 400

        agent_id_param = data.get("agent_id")
        agent_entity = None
        if agent_id_param:
            agent_entity = Agent.query.get(agent_id_param)
        if not agent_entity and agent_label:
            normalized_slug = _slugify_dash(agent_label)
            agent_entity = (
                Agent.query.filter(func.lower(Agent.label) == normalized_slug.lower()).first()
                or Agent.query.filter(func.lower(Agent.name) == agent_label.lower()).first()
            )

        tile = DashboardTile(
            agent_label=agent_label,
            name=name,
            description=description,
            variables=variables,
            query=query,
            report_file=data.get("report_file"), 
            report_path=data.get("report_path") 
        )

        tile_v2_payload = None
        tile_v2 = None
        if agent_entity:
            tab_number = _parse_int_field(data.get("tab_number"), default=0, minimum=0)
            group_number = _parse_int_field(data.get("group_number"), default=0, minimum=0)
            tab_name = (data.get("tab_name") or "Overview").strip() or "Overview"

            var_entries = {}
            if variables:
                for raw in str(variables).split(","):
                    key = (raw or "").strip()
                    if key and key not in var_entries:
                        var_entries[key] = ""

            next_order = (
                db.session.query(func.max(DashboardTileV2.order_index))
                .filter_by(agent_id=agent_entity.id, tab_number=tab_number, group_number=group_number)
                .scalar()
            )
            tile_v2 = DashboardTileV2(
                agent_id=agent_entity.id,
                name=name,
                description=description,
                query_text=query,
                query_type='natural',
                variables=var_entries,
                tab_number=tab_number,
                tab_name=tab_name,
                group_number=group_number,
                order_index=(next_order or -1) + 1,
            )
            db.session.add(tile_v2)

        db.session.add(tile)
        db.session.commit()

        if tile_v2:
            tile_v2_payload = tile_v2.to_dict()

        response_payload = {
            "message": "Tile created",
            "uuid": tile.uuid,
            "tile": tile.to_dict()
        }
        if tile_v2_payload:
            response_payload["tile_v2"] = tile_v2_payload

        return jsonify(response_payload), 201

    except Exception as e:
        print("[/api/dashboard/tiles] Error:", e)
        return jsonify({"error": str(e)}), 500

@app.route("/api/dashboard/tiles/<tile_uuid>", methods=["PUT"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def update_dashboard_tile_db(tile_uuid):
    """Update a dashboard tile in database."""
    try:
        data = request.get_json(force=True) or {}

        # Phase 1 tiles live in DashboardTileV2; fall back to legacy table if needed
        tile = db.session.query(DashboardTileV2).filter_by(uuid=tile_uuid).first()
        if not tile:
            tile = db.session.query(DashboardTile).filter_by(uuid=tile_uuid).first()
        if not tile:
            return jsonify({"error": "Tile not found"}), 404

        # Update fields
        if "name" in data:
            tile.name = data["name"]
        if "description" in data:
            tile.description = data["description"]
        if "variables" in data:
            tile.variables = data["variables"]
        if "query" in data:
            if isinstance(tile, DashboardTileV2):
                tile.query_text = data["query"]
            else:
                tile.query = data["query"]

        db.session.commit()

        return jsonify({
            "message": "Tile updated",
            "tile": tile.to_dict()
        }), 200

    except Exception as e:
        print(f"[/api/dashboard/tiles/{tile_uuid}] Error:", e)
        return jsonify({"error": str(e)}), 500

@app.route("/api/dashboard/tiles/<tile_uuid>", methods=["DELETE"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def delete_dashboard_tile_db(tile_uuid):
    """Delete a dashboard tile from database."""
    try:
        tile = db.session.query(DashboardTileV2).filter_by(uuid=tile_uuid).first()
        if not tile:
            tile = db.session.query(DashboardTile).filter_by(uuid=tile_uuid).first()
        if not tile:
            return jsonify({"error": "Tile not found"}), 404

        db.session.delete(tile)
        db.session.commit()

        return jsonify({"message": "Tile deleted"}), 200

    except Exception as e:
        print(f"[/api/dashboard/tiles/{tile_uuid}] Error:", e)
        return jsonify({"error": str(e)}), 500

@app.route("/api/dashboard/tiles/<tile_uuid>/execute", methods=["POST"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def execute_and_store_tile(tile_uuid):
    """
    Execute a dashboard tile query and store the results.

    Supports both V2 (legacy) and V3 (auto-generated) tiles:
    - V3 tiles (with generated_sql + chart_template): Execute SQL directly and merge with template
    - V2 tiles (legacy): Use /user_query endpoint for compatibility

    IMPORTANT - RESPONSE FORMAT (what frontend receives):
    {
        "message": "V3 tile executed successfully via Agent",
        "chart": {
            "option": {
                <-- ACTUAL ECHARTS CONFIG (NOT NESTED!) -->
                "series": [{"data": [...], "name": "...", "type": "bar"}],
                "xAxis": {"data": [...], "type": "category"},
                "yAxis": {"type": "value"},
                "title": {"text": "..."},
                "tooltip": {"trigger": "axis"}
            },
            "title": "Question/Title"
        },
        "rows_returned": 23,
        "generated_sql": "SELECT ...",
        "from_agent": true
    }

    CRITICAL: chart.option MUST contain the ECharts config directly!
    Do NOT nest it as chart.option.option!

    Data flow notes:
    1. Agent returns: response["option"] = {chart_type, description, option{...}, title}
    2. Storage stores: chart_template = same structure (full tile template)
    3. This function must EXTRACT the nested "option" field for frontend!
    4. Frontend receives: chart.option = {series, xAxis, yAxis, ...} (ECharts config)
    """
    try:
        from datetime import datetime

        # Get the tile from database
        tile = db.session.query(DashboardTileV2).filter_by(uuid=tile_uuid).first()
        if not tile:
            return jsonify({"error": "Tile not found"}), 404

        # Get variables from request
        data = request.get_json(force=True) or {}
        variables = data.get("variables", {})

        # ===== V3 TILE HANDLING (Auto-Generated via Agent System) =====
        # Execute as V3 if it has SQL, or if it's missing SQL/template (needs to be generated)
        has_generated_sql = hasattr(tile, 'generated_sql') and tile.generated_sql
        has_chart_template = hasattr(tile, 'chart_template') and tile.chart_template
        should_use_v3 = has_generated_sql or (not has_generated_sql and not has_chart_template)

        if should_use_v3:
            print(f"[V3 Tile] Executing tile via Agent system: {tile.name}")

            try:
                # Get the agent record to retrieve table_name for proper routing
                agent_record = db.session.get(Agent, tile.agent_id)
                if not agent_record:
                    return jsonify({"error": f"Agent {tile.agent_id} not found"}), 404

                # --- HIERARCHICAL TABLE RESOLUTION ---
                # Handle main agents (level=0) vs sub-agents (level=1+)
                # Main agents access reports through children; sub-agents have direct links

                if agent_record.level == 0:
                    # ===== MAIN AGENT (level=0) =====
                    # Main agents don't have direct reports; they access via children
                    # Use get_all_child_reports() to retrieve all accessible tables
                    logger.info(f"[V3 Tile] Resolving table for MAIN AGENT (id={tile.agent_id}, level=0)")
                    child_reports = agent_record.get_all_child_reports()
                    if not child_reports:
                        logger.error(f"[V3 Tile] Main agent {tile.agent_id} has no accessible child reports")
                        return jsonify({"error": f"Main agent {tile.agent_id} has no accessible reports"}), 400

                    # Extract table names from all child reports
                    table_names = [report.db_table_name for report in child_reports if report.db_table_name]
                    if not table_names:
                        logger.error(f"[V3 Tile] Main agent {tile.agent_id} child reports have no configured tables")
                        return jsonify({"error": f"Main agent {tile.agent_id} has no tables configured"}), 400

                    # For now, use first table (future: support multi-table JOIN queries)
                    table_name = table_names[0]

                    logger.info(f"[V3 Tile] Main agent {tile.agent_id} HAS ACCESS TO {len(table_names)} TABLE(S): {table_names}")
                    logger.info(f"[V3 Tile] USING TABLE: {table_name}")
                else:
                    # ===== SUB-AGENT (level=1+) =====
                    # Sub-agents have direct AgentReport links to their table
                    logger.info(f"[V3 Tile] Resolving table for SUB-AGENT (id={tile.agent_id}, level={agent_record.level})")
                    agent_report = db.session.query(AgentReport).filter_by(agent_id=tile.agent_id).first()
                    if not agent_report or not agent_report.report:
                        logger.error(f"[V3 Tile] Sub-agent {tile.agent_id} has no linked AgentReport")
                        return jsonify({"error": f"Sub-agent {tile.agent_id} has no linked report"}), 400

                    table_name = agent_report.report.db_table_name
                    if not table_name:
                        logger.error(f"[V3 Tile] Sub-agent {tile.agent_id} report has no db_table_name configured")
                        return jsonify({"error": f"Sub-agent {tile.agent_id} report has no table_name"}), 400

                    logger.info(f"[V3 Tile] Sub-agent {tile.agent_id} USING TABLE: {table_name}")

                logger.info(f"[V3 Tile] Table: {table_name} | Question: {tile.name[:80]}")

                # Always regenerate tile via SQLAgent for fresh data
                print(f"[V3 Tile] Running agent workflow to get fresh data...")

                # Initialize SQLAgent to run the full workflow
                from sql_agent.agents.graph import SQLAgent

                agent_system = SQLAgent()

                # Run the agent with the tile's natural language query
                # Use the tile's agent_id and table_name for proper routing
                final_state = agent_system.run(
                    user_query=tile.name,  # The natural language question stored in tile name
                    conversation_id=1,
                    agent_id=tile.agent_id,
                    table_name=table_name,  # Properly populated from agent record
                    recursion_limit=100  # Allow more retries for SQL generation
                )

                print(f"[V3 Tile] Agent completed execution")

                # Get row count from the agent's query result
                query_result = final_state.get("query_result", [])
                rows_returned = len(query_result) if query_result else 0

                # ===== PREPARE CHART RESPONSE =====
                # NOTE: Data flow for chart response:
                #
                # AGENT RESPONSE FORMAT (from SQLAgent.run()):
                # {
                #     "responses": [{
                #         "type": "echart",
                #         "option": {
                #             "chart_type": "bar",
                #             "description": "...",
                #             "option": { <-- ACTUAL ECHARTS CONFIG (series, xAxis, yAxis, etc.) },
                #             "title": "..."
                #         }
                #     }]
                # }
                #
                # What we extract (chart_response):
                # response["option"] = {
                #     "chart_type": "bar",
                #     "description": "...",
                #     "option": { <-- ACTUAL ECHARTS CONFIG },
                #     "title": "..."
                # }
                #
                # What frontend EXPECTS:
                # {
                #     "chart": {
                #         "option": { <-- ACTUAL ECHARTS CONFIG (series, xAxis, yAxis) },
                #         "title": "..."
                #     }
                # }
                #
                # IMPORTANT: We must extract nested "option" field from tile template!

                chart_response = None

                # Extract chart response from the agent's responses array
                # Agent returns: responses[].option which is a FULL TILE TEMPLATE with nested "option"
                responses = final_state.get("responses", [])

                # Find the echart response (preferred) or table response
                for response in responses:
                    if response.get("type") == "echart":
                        # response["option"] is the FULL TILE TEMPLATE
                        # It contains: chart_type, description, option (ECharts), title, etc.
                        chart_response = response.get("option", {})
                        break
                    elif response.get("type") == "table" and not chart_response:
                        # Fallback to table if no chart
                        chart_response = response

                # Prepare response data for caching (limit to ~50 rows)
                # IMPORTANT: Convert Decimal and datetime objects to JSON-serializable types
                # WHY: PostgreSQL returns Decimal and datetime objects, but JSONB columns
                # require everything to be JSON-serializable. This was causing errors:
                # "TypeError: Object of type Decimal is not JSON serializable"
                # "TypeError: Object of type datetime is not JSON serializable"
                from decimal import Decimal

                def serialize_for_json(obj):
                    """
                    Convert non-JSON-serializable types to JSON-compatible types.

                    This is CRITICAL when storing to JSONB columns!
                    PostgreSQL returns Decimal for NUMERIC/DECIMAL columns and
                    datetime for TIMESTAMP columns, but these must be converted
                    before storing in JSONB columns.
                    """
                    if isinstance(obj, Decimal):
                        return float(obj)  # Convert Decimal to float
                    elif isinstance(obj, datetime):
                        return obj.isoformat()  # Convert datetime to ISO string
                    elif isinstance(obj, dict):
                        # Recursively convert dict values
                        return {k: serialize_for_json(v) for k, v in obj.items()}
                    elif isinstance(obj, (list, tuple)):
                        # Recursively convert list items
                        return [serialize_for_json(item) for item in obj]
                    return obj  # Return as-is for primitives (str, int, bool, None)

                # Get the SQL used
                sql_used = final_state.get("generated_sql", "")

                # Check if we got any results
                if rows_returned == 0:
                    print(f"[V3 Tile] Query returned no results for: {tile.name[:80]}")
                    # Return empty state response instead of failing
                    return jsonify({
                        "message": "Query returned no results",
                        "chart": {
                            "option": {},
                            "title": tile.name[:100] if tile.name else "Query Results"
                        },
                        "rows_returned": 0,
                        "generated_sql": sql_used,
                        "from_agent": True,
                        "empty_result": True
                    }), 200

                # Wrap chart in proper format for frontend
                # CRITICAL: chart_response at this point is the FULL TILE TEMPLATE from:
                #   - Agent response["option"], or
                #   - EChartsTemplateBuilder.populate_template()
                #
                # Both return format:
                # {
                #     "chart_type": "bar",
                #     "description": "...",
                #     "option": { <-- ACTUAL ECHARTS CONFIG HERE },
                #     "title": "..."
                # }
                #
                # We MUST extract the nested "option" field!
                # Frontend expects:
                # {
                #     "chart": {
                #         "option": { <-- ECHARTS CONFIG (series, xAxis, yAxis, etc.) },
                #         "title": "..."
                #     }
                # }

                if isinstance(chart_response, dict):
                    # Check if this is a full tile template (has 'option' and 'chart_type')
                    if chart_response.get("option") and chart_response.get("chart_type"):
                        # EXTRACT the nested ECharts config!
                        echarts_config = chart_response.get("option", {})
                        chart_response_wrapped = {
                            "option": echarts_config,  # <-- THIS is the actual ECharts data!
                            "title": chart_response.get("title") or tile.name[:100] or "Query Results"
                        }
                    else:
                        # This is already just the ECharts config (shouldn't normally happen)
                        chart_response_wrapped = {
                            "option": chart_response,
                            "title": tile.name[:100] if tile.name else "Query Results"
                        }
                else:
                    # Fallback for non-dict responses
                    chart_response_wrapped = {
                        "option": chart_response,
                        "title": tile.name[:100] if tile.name else "Query Results"
                    }

                return jsonify({
                    "message": "V3 tile executed successfully via Agent",
                    "chart": chart_response_wrapped,  # <-- Frontend receives this structure
                    "rows_returned": rows_returned,
                    "generated_sql": sql_used,
                    "from_agent": True
                }), 200

            except Exception as e:
                print(f"[V3 Tile Error] Agent execution failed: {e}")
                import traceback
                traceback.print_exc()
                return jsonify({"error": f"V3 tile execution failed: {str(e)}"}), 500

        # ===== V2 TILE HANDLING (Legacy) =====
        print(f"[V2 Tile] Using legacy execution for tile: {tile.name}")

        # Compile the prompt with variables
        compiled_query = tile.query_text
        for key, value in variables.items():
            compiled_query = compiled_query.replace(f"${key}", str(value))
            import re
            compiled_query = re.sub(
                rf'\${key}\s*:\s*[\'"][^\'"]*[\'"]',
                f'${key}:\'{value}\'',
                compiled_query
            )

        # Call /user_query for legacy tiles
        with current_app.test_request_context("/user_query", method="POST", json={"question": compiled_query, "agent_id": tile.agent_id}):
            resp = current_app.full_dispatch_request()
            if resp.status_code != 200:
                return jsonify({"error": f"Query execution failed: {resp.get_data(as_text=True)}"}), 500
            organize_data = resp.get_json()

        # Normalize responses
        responses = []
        if organize_data.get("response_type") == "multi":
            responses = organize_data.get("responses", [])
        elif "responses" in organize_data:
            responses = organize_data["responses"]
        else:
            responses = [organize_data] if organize_data else []

        # Prefer structured responses if available
        structured_responses = [r for r in responses if r.get("type") in ["table", "echart"]]
        final_responses = structured_responses or responses or [{"type": "text", "content": "No valid responses"}]

        # Detect content type
        content_type = "mixed"
        if any(r.get("type") == "echart" for r in final_responses):
            content_type = "chart"
        elif any(r.get("type") == "table" for r in final_responses):
            content_type = "table"
        elif any(r.get("type") == "text" for r in final_responses):
            content_type = "text"

        # Save results back to DB
        tile.cached_result = final_responses
        tile.chart_type = content_type
        tile.cache_expires_at = datetime.utcnow()
        tile.last_executed = datetime.utcnow()
        tile.updated_at = datetime.utcnow()
        db.session.commit()

        return jsonify({
            "message": "V2 tile executed successfully",
            "tile": tile.to_dict(include_cached=True),
            "responses": final_responses,
            "compiled_query": compiled_query
        }), 200

    except Exception as e:
        print(f"[/api/dashboard/tiles/{tile_uuid}/execute] Error:", e)
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route("/api/dashboard/tiles/<tile_uuid>/reset", methods=["POST"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def reset_dashboard_tile(tile_uuid):
    """Reset a dashboard tile by clearing cached content and forcing fresh execution."""
    try:
        # Get the tile from database - PHASE 1: Use DashboardTileV2
        tile = db.session.query(DashboardTileV2).filter_by(uuid=tile_uuid).first()
        if not tile:
            return jsonify({"error": "Tile not found"}), 404

        # Clear cached content and reset execution timestamp - PHASE 1: Use cached_result
        tile.cached_result = None
        tile.cache_expires_at = None
        tile.chart_type = None

        db.session.commit()

        print(f"[INFO] Reset tile {tile.name} - cleared cached content")

        return jsonify({
            "message": f"Tile '{tile.name}' has been reset successfully",
            "tile": tile.to_dict()
        }), 200

    except Exception as e:
        print(f"[/api/dashboard/tiles/{tile_uuid}/reset] Error:", e)
        return jsonify({"error": str(e)}), 500

@app.route("/api/dashboard/tiles/reset-all", methods=["POST"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def reset_all_dashboard_tiles():
    """Reset all dashboard tiles by clearing cached content."""
    try:
        data = request.get_json(force=True) or {}
        agent_label = data.get("agent_label")

        # Build query - PHASE 1: Use DashboardTileV2
        query = db.session.query(DashboardTileV2)

        # PHASE 1: Find agent by label and filter by agent_id
        if agent_label:
            agent = db.session.query(Agent).filter_by(name=agent_label).first()
            if agent:
                query = query.filter_by(agent_id=agent.id)

        tiles = query.all()
        reset_count = 0

        for tile in tiles:
            # PHASE 1: Use cached_result
            tile.cached_result = None
            tile.cache_expires_at = None
            tile.chart_type = None
            reset_count += 1

        db.session.commit()

        print(f"[INFO] Reset {reset_count} tiles" + (f" for agent '{agent_label}'" if agent_label else ""))

        return jsonify({
            "message": f"Successfully reset {reset_count} tiles" + (f" for agent '{agent_label}'" if agent_label else ""),
            "reset_count": reset_count
        }), 200

    except Exception as e:
        print(f"[/api/dashboard/tiles/reset-all] Error:", e)
        return jsonify({"error": str(e)}), 500

# ===== COMMON PROMPTS DATABASE ENDPOINTS =====

@app.route("/api/common-prompts", methods=["GET"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def get_common_prompts():
    try:
        agent_label = request.args.get("agent_label")
        report_title = request.args.get("report_title")

        base_query = CommonPrompt.query
        if agent_label and agent_label not in ("undefined", "null", ""):
            base_query = base_query.filter(CommonPrompt.agent_label == agent_label)
        else:
            agent_label = None

        prompts = []

        if report_title:
            # Case: report-level CAQs
            prompts = base_query.filter(
                func.lower(CommonPrompt.report_title) == func.lower(report_title.strip())
            ).all()

            if not prompts:
                # Fallback ? agent-level
                prompts = base_query.filter(CommonPrompt.report_title.is_(None)).all()

        else:
            # Case: agent-level dashboard
            prompts = base_query.filter(CommonPrompt.report_title.is_(None)).all()
            if not prompts:
                # Fallback ? include ALL report-level CAQs for this agent
                prompts = base_query.filter(CommonPrompt.report_title.isnot(None)).all()

        return jsonify([p.to_dict() for p in prompts]), 200

    except Exception as e:
        print("[/api/common-prompts] Error:", e)
        return jsonify({"error": str(e)}), 500

@app.route("/api/common-prompts", methods=["POST"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def create_common_prompt():
    try:
        data = request.get_json(force=True) or {}

        agent_label = data.get("agent_label") or data.get("label")
        report_title = data.get("report_title")  # NEW
        prompt_text = data.get("prompt_text") or data.get("prompt")
        name = data.get("name", "")
        workflow_file = data.get("workflow_file")  # optional

        if not agent_label or not prompt_text:
            return jsonify({"error": "agent_label and prompt_text are required"}), 400

        prompt = CommonPrompt(
            agent_label=agent_label,
            report_title=report_title,
            prompt_text=prompt_text,
            name=name,
            workflow_file=workflow_file
        )
        db.session.add(prompt)
        db.session.commit()

        return jsonify({"message": "Prompt created", "prompt": prompt.to_dict()}), 201
    except Exception as e:
        print("[/api/common-prompts] Error:", e)
        return jsonify({"error": str(e)}), 500

@app.route("/api/common-prompts/<int:prompt_id>", methods=["DELETE"])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def delete_common_prompt_db(prompt_id):
    """Delete a common prompt from database."""
    try:
        prompt = db.session.query(CommonPrompt).get(prompt_id)
        if not prompt:
            return jsonify({"error": "Prompt not found"}), 404

        db.session.delete(prompt)
        db.session.commit()

        return jsonify({"message": "Prompt deleted"}), 200

    except Exception as e:
        print(f"[/api/common-prompts/{prompt_id}] Error:", e)
        return jsonify({"error": str(e)}), 500


# ===== STATIC FILE SERVING FOR PRODUCTION =====

@app.route('/reports/<path:filename>')
def serve_reports(filename):
    """Serve CSV reports from the shared reports directory (preferred) or legacy frontend copies."""
    try:
        candidate_paths = []

        # Preferred: backend-managed reports directory (outside frontend to avoid hot reloads).
        candidate_paths.append(REPORT_STORAGE_DIR / filename)

        # Legacy fallback: files inside the React app (build or public) so older assets still resolve.
        is_production = os.getenv('FLASK_ENV') == 'production'
        frontend_dir = "build" if is_production else "public"
        legacy_dir = Path(project_root) / "frontend" / frontend_dir / "reports"
        candidate_paths.append(legacy_dir / filename)

        for path in candidate_paths:
            if path.is_file():
                return send_from_directory(path.parent, path.name)

        raise FileNotFoundError(f"{filename} not found in known report directories.")
    except Exception as e:
        print(f"Error serving report {filename}: {e}")
        return jsonify({"error": f"Report file not found: {filename}"}), 404

@app.route('/dashboards/<path:filename>')
def serve_dashboards(filename):
    """Serve dashboard CSV files from build/dashboards or public/dashboards"""
    try:
        is_production = os.getenv('FLASK_ENV') == 'production'
        frontend_dir = "build" if is_production else "public"
        dashboards_dir = os.path.join(project_root, 'frontend', frontend_dir, 'dashboards')
        return send_from_directory(dashboards_dir, filename)
    except Exception as e:
        print(f"Error serving dashboard {filename}: {e}")
        return jsonify({"error": f"Dashboard file not found: {filename}"}), 404

@app.route('/workflows/<path:filename>')
def serve_workflows(filename):
    """Serve workflow CSV files from build/workflows or public/workflows"""
    try:
        is_production = os.getenv('FLASK_ENV') == 'production'
        frontend_dir = "build" if is_production else "public"
        workflows_dir = os.path.join(project_root, 'frontend', frontend_dir, 'workflows')
        return send_from_directory(workflows_dir, filename)
    except Exception as e:
        print(f"Error serving workflow {filename}: {e}")
        return jsonify({"error": f"Workflow file not found: {filename}"}), 404


# ===== LANGGRAPH INGEST + QUERY ENDPOINTS =====

def _make_json_safe(value):
    """Convert common non-JSON types (Decimal, datetime) into serializable values."""
    if isinstance(value, list):
        return [_make_json_safe(item) for item in value]
    if isinstance(value, dict):
        return {k: _make_json_safe(v) for k, v in value.items()}
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _resolve_table_name(agent_id: Optional[int], provided_table: Optional[str]) -> Optional[str]:
    """Resolve a table name using either a provided value or the agent's linked reports."""
    if provided_table:
        return provided_table

    if not agent_id:
        return None

    agent = db.session.get(Agent, agent_id)
    if not agent:
        return None

    # Prefer direct AgentReport link
    direct_link = (
        db.session.query(AgentReport)
        .filter_by(agent_id=agent_id)
        .order_by(AgentReport.display_order)
        .first()
    )
    if direct_link and direct_link.report and direct_link.report.db_table_name:
        return direct_link.report.db_table_name

    # Fall back to any child reports (main agents)
    try:
        for report in agent.get_all_child_reports():
            if report.db_table_name:
                return report.db_table_name
    except Exception:
        pass

    return None


def _log_query_execution(
    conversation_id: Optional[int],
    user_question: str,
    generated_sql: Optional[str],
    sql_attempt_num: int,
    rows_returned: int,
    error_message: Optional[str],
):
    """Lightweight execution logger that creates query_executions table on first use."""
    try:
        engine = db.get_engine()
        dialect = engine.url.get_backend_name()

        if dialect == "sqlite":
            create_sql = """
                CREATE TABLE IF NOT EXISTS query_executions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id INTEGER,
                    user_question TEXT,
                    generated_sql TEXT,
                    sql_attempt_num INTEGER DEFAULT 0,
                    rows_returned INTEGER,
                    error_message TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """
        else:
            create_sql = """
                CREATE TABLE IF NOT EXISTS query_executions (
                    id SERIAL PRIMARY KEY,
                    conversation_id INTEGER,
                    user_question TEXT,
                    generated_sql TEXT,
                    sql_attempt_num INTEGER DEFAULT 0,
                    rows_returned INTEGER,
                    error_message TEXT,
                    created_at TIMESTAMP DEFAULT NOW()
                )
            """

        with engine.begin() as conn:
            conn.execute(text(create_sql))

            conn.execute(
                text("""
                    INSERT INTO query_executions
                    (conversation_id, user_question, generated_sql, sql_attempt_num, rows_returned, error_message, created_at)
                    VALUES (:conversation_id, :user_question, :generated_sql, :sql_attempt_num, :rows_returned, :error_message, :created_at)
                """),
                {
                    "conversation_id": conversation_id,
                    "user_question": user_question,
                    "generated_sql": generated_sql,
                    "sql_attempt_num": sql_attempt_num,
                    "rows_returned": rows_returned,
                    "error_message": error_message,
                    "created_at": datetime.utcnow(),
                },
            )
    except Exception as exc:  # pragma: no cover - defensive logging only
        logger.warning("Failed to log query execution: %s", exc)


def _ensure_uploaded_files_schema():
    """
    Make sure uploaded_files has the optional S3 columns expected by models_sql.
    Adds columns if they are missing (Postgres) and skips on failure so ingest can continue.
    """
    try:
        engine = db.get_engine()
        dialect = engine.url.get_backend_name()
        if dialect == "sqlite":
            return
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE uploaded_files ADD COLUMN IF NOT EXISTS s3_key VARCHAR(500)"))
            conn.execute(text("ALTER TABLE uploaded_files ADD COLUMN IF NOT EXISTS s3_bucket VARCHAR(255)"))
            conn.execute(text("ALTER TABLE uploaded_files ADD COLUMN IF NOT EXISTS s3_url VARCHAR(500)"))
    except Exception as exc:  # pragma: no cover - defensive
        logger.warning("Could not ensure uploaded_files schema: %s", exc)


@app.route("/api/ingest/upload-csv", methods=["POST"])
@cross_origin()
def ingest_upload_csv():
    """
    Upload a CSV, ingest it into the SQL pipeline, and register an agent/report for LangGraph queries.

    Returns metadata required by the /api/langgraph/ask endpoint:
    - agent_id and table_name for routing queries
    - vector collection and metaquery path details for debugging
    """
    try:
        _ensure_uploaded_files_schema()

        if "file" not in request.files:
            return jsonify({"success": False, "error": "No file provided"}), 400

        upload = request.files["file"]
        if not upload or not upload.filename:
            return jsonify({"success": False, "error": "Empty file upload"}), 400

        dataset_name = (request.form.get("dataset_name") or Path(upload.filename).stem or "").strip()
        if not dataset_name:
            dataset_name = f"dataset_{uuid.uuid4().hex[:6]}"

        file_bytes = upload.read()
        if not file_bytes:
            return jsonify({"success": False, "error": "File is empty"}), 400

        # Prevent duplicate dataset names (UploadedFile.dataset_name is unique)
        existing_upload = UploadedFile.query.filter_by(dataset_name=dataset_name).first()
        if existing_upload:
            return jsonify({
                "success": False,
                "error": f"dataset_name '{dataset_name}' already exists. Choose a different name."
            }), 400

        # Ingest via SQL generation pipeline (creates table + vectors)
        ingest_result = ingest_csv_for_sql(
            file_content=file_bytes,
            original_filename=upload.filename,
            dataset_name=dataset_name,
            uploaded_by=request.form.get("user_id")
        )

        if not ingest_result.get("success"):
            return jsonify(ingest_result), 400

        uploaded_file = None
        if ingest_result.get("file_id"):
            uploaded_file = UploadedFile.query.get(ingest_result["file_id"])

        analysis = uploaded_file.column_analysis if uploaded_file and uploaded_file.column_analysis else None
        ddl = None
        try:
            ddl, _ = generate_table_schema(analysis or {"columns": {}})
        except Exception as ddl_exc:
            logger.warning("Could not generate DDL for %s: %s", dataset_name, ddl_exc)

        table_name = ingest_result.get("table_name") or (uploaded_file.db_table_name if uploaded_file else None)
        if not table_name:
            return jsonify({"success": False, "error": "Table name could not be determined"}), 500

        # Prepare report storage info
        safe_filename = secure_filename(upload.filename) or f"{dataset_name}.csv"
        s3_key = f"reports/{safe_filename}"
        local_path = _persist_report_local_copy(file_bytes, safe_filename, s3_key=s3_key, overwrite=True)
        if not local_path:
            try:
                fallback_path = REPORT_STORAGE_DIR / safe_filename
                fallback_path.parent.mkdir(parents=True, exist_ok=True)
                fallback_path.write_bytes(file_bytes)
                local_path = fallback_path
            except Exception as write_exc:
                logger.warning("Failed to persist local copy of %s: %s", safe_filename, write_exc)

        # Create agent + report records
        agent_name, agent_label = _generate_unique_agent_identity(dataset_name.replace("_", " ").title())
        agent = Agent(
            name=agent_name,
            label=agent_label,
            icon="FileSpreadsheet",
            description=f"Dataset '{dataset_name}' ingested for LangGraph queries",
            level=0,  # Root-level so it appears in the agent sidebar
            parent_agent_id=None,
        )
        db.session.add(agent)
        db.session.flush()

        report = Report(
            title=dataset_name.replace("_", " ").title() or safe_filename,
            original_filename=safe_filename,
            s3_key=s3_key,
            s3_bucket="local",
            db_table_name=table_name,
            description=f"SQL dataset uploaded for {dataset_name}",
            row_count=ingest_result.get("row_count"),
            column_count=ingest_result.get("column_count"),
            columns=analysis.get("columns") if analysis else None,
            vector_collection_name=ingest_result.get("vector_collection"),
            file_size_bytes=len(file_bytes),
            file_hash=hashlib.sha256(file_bytes).hexdigest(),
        )
        if ddl:
            report.schema_ddl = ddl

        db.session.add(report)
        db.session.flush()

        db.session.add(AgentReport(agent_id=agent.id, report_id=report.id, display_order=0))
        db.session.commit()

        metaquery_chromadb_path = Path(project_root) / "metaquery_data" / table_name
        metaquery_chromadb_path.mkdir(parents=True, exist_ok=True)

        return jsonify({
            "success": True,
            "message": "Dataset ingested for LangGraph",
            "file_id": ingest_result.get("file_id"),
            "agent_id": agent.id,
            "report_id": report.id,
            "dataset_name": dataset_name,
            "table_name": table_name,
            "row_count": ingest_result.get("row_count"),
            "column_count": ingest_result.get("column_count"),
            "vector_collection": ingest_result.get("vector_collection"),
            "document_counts": ingest_result.get("document_counts"),
            "metaquery_chromadb_path": str(metaquery_chromadb_path),
            "s3_url": str(local_path) if local_path else f"local://{s3_key}",
            "schema_ddl": ddl,
        })

    except Exception as e:
        db.session.rollback()
        logger.exception("Error ingesting CSV for LangGraph: %s", e)
        return jsonify({"success": False, "error": str(e)}), 500


@app.route("/api/langgraph/ask", methods=["POST"])
@cross_origin()
def langgraph_ask():
    """
    Route all user questions through the LangGraph SQL agent.

    Expected payload:
    {
        "question": "...",
        "agent_id": 123,            # optional if table_name provided
        "table_name": "data_test",  # optional if agent_id resolves to a table
        "conversation_id": 1,
        "skip_summarization": false
    }
    """
    try:
        payload = request.get_json(force=True) or {}
        question = (payload.get("question") or "").strip()
        if not question:
            return jsonify({"success": False, "error": "question is required"}), 400

        agent_id = payload.get("agent_id")
        table_name = _resolve_table_name(agent_id, payload.get("table_name"))
        if not table_name:
            return jsonify({"success": False, "error": "table_name is required"}), 400

        try:
            conversation_id = int(payload.get("conversation_id") or 1)
        except (TypeError, ValueError):
            conversation_id = 1
        skip_summary = _parse_bool_field(payload.get("skip_summarization"), default=False)
        recursion_limit = payload.get("recursion_limit", 100)

        from sql_agent.agents.graph import SQLAgent  # local import to avoid startup cost

        agent_system = SQLAgent()
        final_state = agent_system.run(
            user_query=question,
            conversation_id=conversation_id,
            agent_id=agent_id or 1,
            table_name=table_name,
            skip_summarization=skip_summary,
            recursion_limit=recursion_limit,
        )

        trace = final_state.get("execution_trace", [])
        responses = _make_json_safe(final_state.get("responses", []))
        query_result = final_state.get("query_result")
        if query_result is not None:
            query_result = _make_json_safe(query_result)

        rows_returned = len(final_state.get("query_result") or [])
        success_flag = final_state.get("error") is None

        result_payload = {
            "success": success_flag,
            "agent_id": agent_id,
            "table_name": table_name,
            "trace": trace,
            "execution_trace": trace,
            "responses": responses,
            "rows_returned": rows_returned,
            "generated_sql": final_state.get("generated_sql"),
            "sql": final_state.get("generated_sql"),
        }

        if query_result is not None:
            result_payload["query_result"] = query_result

        if final_state.get("error"):
            result_payload["error"] = final_state.get("error")

        _log_query_execution(
            conversation_id=conversation_id,
            user_question=question,
            generated_sql=final_state.get("generated_sql"),
            sql_attempt_num=final_state.get("sql_attempt_num", 0),
            rows_returned=rows_returned,
            error_message=final_state.get("error"),
        )

        status_code = 200 if success_flag else 207
        return jsonify(result_payload), status_code

    except Exception as e:
        logger.exception("LangGraph ask endpoint failed: %s", e)
        return jsonify({"success": False, "error": str(e)}), 500


# ===== PHASE 1 API ENDPOINTS =====

@app.route('/api/agents/<int:agent_id>/context', methods=['GET'])
def get_agent_context(agent_id):
    """
    UPDATED: Lightweight agent context endpoint

    Returns basic agent information and reports metadata (without heavy data):
    - Agent information with children
    - Reports metadata only (no preview data)

    For specialized data, use dedicated endpoints:
    - /api/agents/<agent_id>/dashboards - for dashboard tiles (level 0 only)
    - /api/agents/<agent_id>/caqs - for CAQs (any level)
    - /api/agents/<agent_id>/preview - for report preview data (level > 0 only)

    Returns:
        {
            "agent": {...},
            "reports": [...] // metadata only
        }
    """
    try:
        # Get agent
        agent = db.session.get(Agent, agent_id)
        if not agent:
            return jsonify({"error": "Agent not found"}), 404

        user, error = _require_agent_access(agent_id)
        if error:
            return error

        # Get reports metadata only (no preview data for performance)
        reports = []
        agent_reports = db.session.query(AgentReport).filter_by(agent_id=agent_id).order_by(AgentReport.display_order).all()
        lineage_map = _fetch_lineage_map([ar.report_id for ar in agent_reports])

        for ar in agent_reports:
            report = ar.report
            if not report:
                print(f"[get_agent_context] Warning: missing report for agent_report ({ar.agent_id}, {ar.report_id})")
                continue
            # Just get the basic metadata, no preview data loading
            report_data = report.to_dict()
            lineage = lineage_map.get(report.id)
            if lineage:
                report_data['sap_context'] = lineage
            reports.append(report_data)

        # Return lightweight context - no dashboards or CAQs
        return jsonify({
            'agent': agent.to_dict(include_children=True),
            'reports': reports
        })

    except Exception as e:
        print(f"Error getting agent context: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/agents/<int:agent_id>/dashboards', methods=['GET'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def get_agent_dashboards(agent_id):
    """
    Get dashboard tiles for main agents (level 0) only

    Returns dashboards organized by tabs and groups with cached results:
    {
        "tabs": [
            {
                "tab_number": 0,
                "tab_name": "Overview",
                "groups": [
                    {
                        "group_number": 0,
                        "tiles": [...]
                    }
                ]
            }
        ]
    }
    """
    try:
        # Get agent and verify it's a main agent (level 0)
        agent = db.session.get(Agent, agent_id)
        if not agent:
            return jsonify({"error": "Agent not found"}), 404

        if agent.level != 0:
            return jsonify({"error": "Dashboards are only available for main agents (level 0)"}), 404

        # Get dashboard tiles for this main agent
        tiles = db.session.query(DashboardTileV2).filter_by(agent_id=agent_id).order_by(
            DashboardTileV2.tab_number,
            DashboardTileV2.group_number,
            DashboardTileV2.order_index
        ).all()

        # Organize tiles by tabs and groups
        tabs_dict = {}
        for tile in tiles:
            tab_num = tile.tab_number
            group_num = tile.group_number

            if tab_num not in tabs_dict:
                tabs_dict[tab_num] = {
                    'tab_number': tab_num,
                    'tab_name': tile.tab_name or f"Tab {tab_num}",
                    'groups': {}
                }

            if group_num not in tabs_dict[tab_num]['groups']:
                tabs_dict[tab_num]['groups'][group_num] = {
                    'group_number': group_num,
                    'tiles': []
                }

            tabs_dict[tab_num]['groups'][group_num]['tiles'].append(tile.to_dict(include_cached=True))

        # Convert to list format
        tabs_list = []
        for tab_num in sorted(tabs_dict.keys()):
            tab = tabs_dict[tab_num]
            tab['groups'] = [
                tabs_dict[tab_num]['groups'][g]
                for g in sorted(tabs_dict[tab_num]['groups'].keys())
            ]
            tabs_list.append(tab)

        return jsonify({'tabs': tabs_list})

    except Exception as e:
        print(f"Error getting agent dashboards: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/agents/<int:agent_id>/caqs', methods=['GET'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def get_agent_caqs(agent_id):
    """
    Get CAQs for any agent level, organized by category

    Optional query parameters:
    - category: Filter by specific category

    Returns:
    [
        {
            "category": "Financial Analysis",
            "caqs": [...]
        }
    ]
    """
    _builder_user, error = _require_agent_builder()
    if error:
        return error
    try:
        # Get agent and verify it exists
        agent = db.session.get(Agent, agent_id)
        if not agent:
            return jsonify({"error": "Agent not found"}), 404

        # Get optional category filter
        category_filter = request.args.get('category')
        report_id_param = request.args.get('report_id')
        include_agent_level = _parse_bool_field(request.args.get('include_agent'), default=True)

        def _group_by_category(caqs_list):
            grouped = {}
            for caq in caqs_list:
                category = caq.category or 'General'
                grouped.setdefault(category, []).append(caq.to_dict())
            return [
                {"category": cat, "caqs": grouped[cat]}
                for cat in sorted(grouped.keys())
            ]

        # Get CAQs for this agent
        query = db.session.query(CAQ).filter_by(agent_id=agent_id)

        if category_filter:
            query = query.filter(CAQ.category == category_filter)

        if report_id_param is not None:
            try:
                report_id = int(report_id_param)
            except (TypeError, ValueError):
                return jsonify({"error": "report_id must be numeric"}), 400

            link_exists = (
                db.session.query(AgentReport.agent_id)
                .filter_by(agent_id=agent_id, report_id=report_id)
                .limit(1)
                .scalar()
            )
            if not link_exists:
                return jsonify({"error": "Report does not belong to this agent"}), 404

            report_query = query.filter(CAQ.report_id == report_id)
            agent_query = query.filter(CAQ.report_id.is_(None)) if include_agent_level else []

            report_caqs = report_query.order_by(CAQ.category, CAQ.order_index).all()
            agent_caqs = []
            if include_agent_level:
                agent_caqs = agent_query.order_by(CAQ.category, CAQ.order_index).all()

            return jsonify({
                "report": _group_by_category(report_caqs),
                "agent": _group_by_category(agent_caqs) if include_agent_level else [],
            })

        caqs = query.filter(CAQ.report_id.is_(None)).order_by(CAQ.category, CAQ.order_index).all()
        return jsonify(_group_by_category(caqs))

    except Exception as e:
        print(f"Error getting agent CAQs: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/agents/<int:agent_id>/caqs', methods=['POST'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def create_agent_caq(agent_id):
    """Create a CAQ for an agent."""
    try:
        agent = db.session.get(Agent, agent_id)
        if not agent:
            return jsonify({"error": "Agent not found"}), 404

        _, error = _require_agent_access(agent_id)
        if error:
            return error

        data = request.get_json(force=True) or {}
        prompt_text = (data.get('prompt') or data.get('prompt_text') or data.get('description') or "").strip()
        if not prompt_text:
            return jsonify({"error": "prompt is required"}), 400

        name = (data.get('name') or data.get('task') or prompt_text[:60]).strip() or "Common Question"
        category = (data.get('category') or data.get('Category') or "General").strip() or "General"
        report_id = data.get('report_id')
        validated_report_id = None
        if report_id is not None:
            try:
                report_id = int(report_id)
            except (TypeError, ValueError):
                return jsonify({"error": "report_id must be numeric"}), 400

            report_obj = db.session.get(Report, report_id)
            if not report_obj:
                return jsonify({"error": "Report not found"}), 404

            link_exists = (
                db.session.query(AgentReport.agent_id)
                .filter_by(agent_id=agent_id, report_id=report_id)
                .limit(1)
                .scalar()
            )
            if not link_exists:
                return jsonify({"error": "Report does not belong to this agent"}), 400
            validated_report_id = report_id

        variables = data.get('variables')
        if isinstance(variables, str):
            try:
                variables = json.loads(variables)
            except Exception:
                variables = {}
        if not isinstance(variables, dict):
            variables = {}

        order_index = data.get('order_index')
        try:
            order_index = int(order_index)
        except (TypeError, ValueError):
            order_index = None

        if order_index is None:
            existing_max = (
                db.session.query(func.max(CAQ.order_index))
                .filter(CAQ.agent_id == agent_id, CAQ.category == category)
                .scalar()
            )
            order_index = ((existing_max or 0) + 1)

        caq = CAQ(
            agent_id=agent_id,
            report_id=validated_report_id,
            name=name,
            prompt=prompt_text,
            category=category,
            order_index=order_index,
            variables=variables,
        )
        db.session.add(caq)
        db.session.commit()

        return jsonify({"message": "CAQ created", "caq": caq.to_dict()}), 201

    except Exception as e:
        print(f"Error creating CAQ: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/agents/<int:agent_id>/caqs/<int:caq_id>', methods=['DELETE'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def delete_agent_caq(agent_id, caq_id):
    """Delete a CAQ for an agent."""
    try:
        agent = db.session.get(Agent, agent_id)
        if not agent:
            return jsonify({"error": "Agent not found"}), 404

        _, error = _require_agent_access(agent_id)
        if error:
            return error

        caq = (
            db.session.query(CAQ)
            .filter(CAQ.id == caq_id, CAQ.agent_id == agent_id)
            .first()
        )
        if not caq:
            return jsonify({"error": "CAQ not found"}), 404

        db.session.delete(caq)
        db.session.commit()

        return jsonify({"message": "CAQ deleted"}), 200

    except Exception as e:
        print(f"Error deleting CAQ: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/agents/<int:agent_id>/preview', methods=['GET'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def get_agent_preview(agent_id):
    """
    Get report preview data for sub agents (level > 0) or leaf parent agents

    Returns reports with full preview data (first 50 rows from S3/CSV):
    [
        {
            "id": 1,
            "title": "Sales Data",
            "preview_data": {
                "columns": ["sku", "quantity", "price"],
                "rows": [{"sku": "ABC123", "quantity": 100, "price": 25.99}, ...]
            },
            ...
        }
    ]
    """
    try:
        # Get agent and ensure preview is allowed for its level
        agent = db.session.get(Agent, agent_id)
        if not agent:
            return jsonify({"error": "Agent not found"}), 404

        if agent.level == 0:
            # Allow preview when this top-level agent is effectively a leaf (no child agents).
            has_child_agents = db.session.query(Agent.id).filter_by(parent_agent_id=agent.id).limit(1).first()
            if has_child_agents:
                return jsonify({"error": "Preview data is only available for sub agents (level > 0)"}), 404

        # Prepare preview loaders (S3 when boto3 is installed, otherwise local files)
        can_use_s3 = False
        get_file_from_s3 = None
        try:
            from s3_utils import get_file_from_s3 as _get_file_from_s3  # type: ignore
            get_file_from_s3 = _get_file_from_s3
            can_use_s3 = True
        except ModuleNotFoundError:
            print("[get_agent_preview] boto3 not installed; using local CSV files for previews.")

        def load_preview_from_local(report_obj):
            """
            Attempt to load preview rows from local CSV copies when S3 is unavailable.
            """
            potential_paths = []
            if report_obj.s3_key:
                potential_paths.extend([
                    Path("frontend/public") / report_obj.s3_key,
                    Path("frontend/build") / report_obj.s3_key,
                    Path(current_app.root_path).parent / "frontend" / "public" / report_obj.s3_key,
                    Path(current_app.root_path).parent / "frontend" / "build" / report_obj.s3_key,
                    Path(report_obj.s3_key)
                ])
                potential_paths.append(REPORT_STORAGE_DIR / Path(report_obj.s3_key).name)
            if report_obj.original_filename:
                potential_paths.extend([
                    Path("frontend/public/reports") / report_obj.original_filename,
                    Path("frontend/build/reports") / report_obj.original_filename,
                    Path(current_app.root_path).parent / "frontend" / "public" / "reports" / report_obj.original_filename,
                    Path(current_app.root_path).parent / "frontend" / "build" / "reports" / report_obj.original_filename,
                    REPORT_STORAGE_DIR / report_obj.original_filename,
                ])

            for path in potential_paths:
                path_obj = Path(path)
                if path_obj.is_file():
                    try:
                        df_local = pd.read_csv(path_obj, nrows=50)
                        print(f"[get_agent_preview] Loaded preview locally from {path_obj}")
                        return df_local
                    except Exception as local_err:
                        print(f"[get_agent_preview] Failed to load local preview from {path_obj}: {local_err}")
            return None

        # Get reports with preview data
        reports = []
        agent_reports = db.session.query(AgentReport).filter_by(agent_id=agent_id).order_by(AgentReport.display_order).all()
        lineage_map = _fetch_lineage_map([ar.report_id for ar in agent_reports])

        for ar in agent_reports:
            report = ar.report
            report_data = report.to_dict()
            lineage = lineage_map.get(report.id)
            if lineage:
                report_data['sap_context'] = lineage

            try:
                df = None

                if can_use_s3 and get_file_from_s3 and report.s3_key and report.s3_bucket:
                    import io

                    result = get_file_from_s3(report.s3_key, report.s3_bucket)

                    if result['success']:
                        content_bytes = result.get('content')
                        if content_bytes:
                            df = pd.read_csv(io.BytesIO(content_bytes), nrows=50)
                            _persist_report_local_copy(
                                content_bytes,
                                preferred_name=report.original_filename,
                                s3_key=report.s3_key,
                            )
                        else:
                            df = None
                        rows_loaded = len(df) if df is not None else 0
                        print(f"[get_agent_preview] Loaded preview from S3 for {report.title}: {rows_loaded} rows")
                    else:
                        print(f"[get_agent_preview] Failed to fetch CSV from S3: {result.get('error')}")

                if df is None:
                    df = load_preview_from_local(report)

                if df is not None:
                    original_columns = list(df.columns)
                    sanitized_columns = [
                        sanitize_preview_column(col_name, idx)
                        for idx, col_name in enumerate(original_columns)
                    ]
                    records = []
                    for raw_row in df.to_dict('records'):
                        sanitized_row = {}
                        for original_col, sanitized_col in zip(original_columns, sanitized_columns):
                            sanitized_row[sanitized_col] = sanitize_preview_value(
                                raw_row.get(original_col)
                            )
                        records.append(sanitized_row)

                    report_data['preview_data'] = {
                        'columns': sanitized_columns,
                        'rows': records
                    }
                else:
                    report_data['preview_data'] = None
            except Exception as e:
                print(f"[get_agent_preview] Could not load preview for {report.title}: {e}")
                import traceback
                traceback.print_exc()
                report_data['preview_data'] = None

            reports.append(report_data)

        return jsonify(reports)

    except Exception as e:
        print(f"Error getting agent preview: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/agents/<int:agent_id>/tiles', methods=['GET'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def get_agent_tiles(agent_id):
    """
    Get dashboard tiles for any agent using the new API pattern

    This replaces the old /api/dashboard/tiles?agent_label=X pattern
    Returns tiles in the same format as the old API for compatibility
    """
    try:
        # Get agent and verify it exists
        agent = db.session.get(Agent, agent_id)
        if not agent:
            return jsonify({"error": "Agent not found"}), 404

        # Get dashboard tiles for this agent (Phase 1: Use DashboardTileV2)
        tiles = db.session.query(DashboardTileV2).filter_by(agent_id=agent_id).order_by(
            DashboardTileV2.tab_number,
            DashboardTileV2.group_number,
            DashboardTileV2.order_index
        ).all()

        # Convert to old API format for compatibility with DashTiles component
        def _variable_names(raw_vars):
            if not raw_vars:
                return []
            # DB may store dict (preferred) or legacy string (comma-separated or JSON)
            if isinstance(raw_vars, dict):
                return list(raw_vars.keys())
            if isinstance(raw_vars, str):
                text = raw_vars.strip()
                if not text:
                    return []
                try:
                    parsed = json.loads(text)
                    if isinstance(parsed, dict):
                        return list(parsed.keys())
                    if isinstance(parsed, list):
                        return [str(v).strip() for v in parsed if str(v).strip()]
                except Exception:
                    pass
                return [part.strip() for part in text.split(",") if part.strip()]
            return []

        tiles_data = []
        for tile in tiles:
            var_names = _variable_names(tile.variables)
            var_value = ", ".join(var_names) if var_names else ""
            tiles_data.append({
                'UUID': tile.uuid,
                'uuid': tile.uuid,  # Both formats for compatibility
                'Name': tile.name,
                'name': tile.name,  # Both formats for compatibility
                'Description': tile.description or '',
                'description': tile.description or '',  # Both formats for compatibility
                'Variables': var_value,
                'variables': var_value,  # Both formats for compatibility
                'Query': tile.query_text or '',
                'query': tile.query_text or '',  # Both formats for compatibility
                'stored_content': tile.cached_result,
                'cached_result': tile.cached_result,  # Both formats for compatibility
                'content_type': tile.chart_type,
                'last_executed': tile.last_executed.isoformat() if tile.last_executed else None
            })

        return jsonify(tiles_data)

    except Exception as e:
        print(f"Error getting agent tiles: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/home-tabs', methods=['GET'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def get_home_tabs():
    """
    Return the list of homepage tabs with agent counts and optional ordering.
    """
    try:
        sync_primary_home_tab_memberships()

        tabs = HomeTab.query.order_by(HomeTab.tab_order.nulls_last(), HomeTab.name.asc()).all()
        response = []

        for tab in tabs:
            if not tab.name or tab.name.lower() == "general":
                continue
            agent_ids = [membership.agent_id for membership in tab.memberships]
            response.append({
                "id": tab.id,
                "name": tab.name,
                "agent_count": len(agent_ids),
                "tab_order": tab.tab_order,
                "agent_ids": agent_ids
            })

        sorted_tabs = sorted(
            response,
            key=lambda tab: (
                tab["tab_order"] if tab.get("tab_order") is not None else float("inf"),
                tab["name"].lower(),
            ),
        )

        return jsonify(sorted_tabs)
    except Exception as e:
        print(f"Error getting home tabs: {e}")
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/home-tabs', methods=['POST'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def create_home_tab_route():
    """
    Create a new reusable home tab and assign selected agents to it.
    """
    try:
        payload = request.get_json(force=True) or {}
        raw_name = payload.get("name")
        normalized_name = normalize_home_tab(raw_name)

        if not normalized_name:
            return jsonify({"error": "Tab name is required"}), 400

        existing = HomeTab.query.filter(func.lower(HomeTab.name) == normalized_name.lower()).first()
        if existing:
            return jsonify({"error": "A tab with that name already exists"}), 409

        tab_order_raw = payload.get("tab_order")
        tab_order_value = None
        if tab_order_raw is not None:
            try:
                tab_order_value = int(tab_order_raw)
            except (TypeError, ValueError):
                return jsonify({"error": "tab_order must be an integer"}), 400

        tab = HomeTab(
            name=normalized_name,
            description=payload.get("description"),
            tab_order=tab_order_value
        )
        db.session.add(tab)
        db.session.flush()

        agent_ids = payload.get("agent_ids") or []
        created_any = False

        for raw_agent_id in agent_ids:
            try:
                agent_id = int(raw_agent_id)
            except (TypeError, ValueError):
                continue

            agent = db.session.get(Agent, agent_id)
            if not agent:
                continue

            membership = HomeTabMembership(agent_id=agent.id, tab_id=tab.id)
            membership.agent = agent
            membership.tab = tab
            db.session.add(membership)
            created_any = True

        if created_any:
            db.session.flush()

        db.session.commit()

        return jsonify({
            "message": "Tab created",
            "tab": tab.to_dict()
        }), 201
    except Exception as e:
        db.session.rollback()
        print(f"Error creating home tab: {e}")
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


def _parse_agent_id_list(raw_ids) -> set[int]:
    valid_ids: set[int] = set()
    if not raw_ids:
        return valid_ids
    for raw in raw_ids:
        try:
            agent_id = int(raw)
        except (TypeError, ValueError):
            continue
        if agent_id >= 0:
            valid_ids.add(agent_id)
    return valid_ids


@app.route('/api/home-tabs/<int:tab_id>', methods=['PATCH'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def update_home_tab_route(tab_id: int):
    """
    Update a reusable home tab's metadata or membership.
    """
    try:
        tab = db.session.get(HomeTab, tab_id)
        if not tab:
            return jsonify({"error": "Tab not found"}), 404

        payload = request.get_json(force=True) or {}
        original_name = normalize_home_tab(tab.name)
        desired_name = original_name

        if "name" in payload:
            candidate = normalize_home_tab(payload.get("name"))
            if not candidate:
                return jsonify({"error": "Tab name cannot be empty"}), 400

            conflict = HomeTab.query.filter(
                func.lower(HomeTab.name) == candidate.lower(),
                HomeTab.id != tab.id
            ).first()
            if conflict:
                return jsonify({"error": "Another tab already uses that name"}), 409

            desired_name = candidate

        if "tab_order" in payload:
            tab_order_raw = payload.get("tab_order")
            if tab_order_raw is None or tab_order_raw == "":
                tab.tab_order = None
            else:
                try:
                    tab.tab_order = int(tab_order_raw)
                except (TypeError, ValueError):
                    return jsonify({"error": "tab_order must be an integer"}), 400

        if "description" in payload:
            description = payload.get("description")
            tab.description = description.strip() if description else None

        if "agent_ids" in payload:
            target_ids = _parse_agent_id_list(payload.get("agent_ids"))
            existing_memberships = {membership.agent_id: membership for membership in tab.memberships}
            existing_ids = set(existing_memberships.keys())

            to_remove = existing_ids - target_ids
            to_add = target_ids - existing_ids

            for agent_id in to_remove:
                membership = existing_memberships.get(agent_id)
                if membership:
                    db.session.delete(membership)

                assignment = AgentHomeTab.query.filter_by(agent_id=agent_id).first()
                if assignment and normalize_home_tab(assignment.tab_name) == original_name:
                    assignment.tab_name = "General"
                    assignment.tab_order = None

            for agent_id in to_add:
                agent = db.session.get(Agent, agent_id)
                if not agent:
                    continue

                membership = HomeTabMembership(agent_id=agent.id, tab_id=tab.id)
                membership.agent = agent
                membership.tab = tab
                db.session.add(membership)

                assignment = AgentHomeTab.query.filter_by(agent_id=agent.id).first()
                existing_name = normalize_home_tab(assignment.tab_name) if assignment else None
                if assignment and existing_name == original_name:
                    assignment.tab_name = desired_name

        if desired_name != original_name:
            tab.name = desired_name
            AgentHomeTab.query.filter(
                func.lower(AgentHomeTab.tab_name) == original_name.lower()
            ).update(
                {"tab_name": desired_name},
                synchronize_session=False
            )

        db.session.commit()
        return jsonify({
            "message": "Tab updated",
            "tab": tab.to_dict()
        }), 200
    except Exception as e:
        db.session.rollback()
        print(f"Error updating home tab {tab_id}: {e}")
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/home-tabs/<int:tab_id>', methods=['DELETE'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def delete_home_tab_route(tab_id: int):
    """
    Delete a reusable home tab and clean up associated assignments.
    """
    try:
        tab = db.session.get(HomeTab, tab_id)
        if not tab:
            return jsonify({"error": "Tab not found"}), 404

        normalized_name = normalize_home_tab(tab.name)

        affected_agent_ids = [membership.agent_id for membership in tab.memberships]

        db.session.delete(tab)

        if affected_agent_ids:
            AgentHomeTab.query.filter(
                AgentHomeTab.agent_id.in_(affected_agent_ids),
                func.lower(AgentHomeTab.tab_name) == normalized_name.lower()
            ).update(
                {"tab_name": None, "tab_order": None},
                synchronize_session=False
            )

        db.session.commit()
        return jsonify({"message": "Tab deleted", "tab_id": tab_id, "name": normalized_name}), 200
    except Exception as e:
        db.session.rollback()
        print(f"Error deleting home tab {tab_id}: {e}")
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/agents', methods=['GET'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def get_agents():
    """
    Get list of all agents (for sidebar)

    Returns hierarchical structure:
    - Level 0 agents with their children
    - Level 1 agents with their grandchildren
    - Each agent includes its reports as 'items'
    """
    try:
        user, error = _require_login()
        if error:
            return error
        sync_primary_home_tab_memberships()

        # Get all level 0 agents
        level_0_agents = db.session.query(Agent).filter_by(level=0).order_by(Agent.name).all()

        result = []
        access_map = _get_agent_access_map() if user.role == 'admin' else {}

        for agent in level_0_agents:
            agent_data = agent.to_dict()
            agent_data['home_tab'] = normalize_home_tab(agent_data.get('home_tab'))
            home_tabs = agent_data.get('home_tabs') or []
            agent_data['home_tabs'] = [
                normalize_home_tab(name)
                for name in home_tabs
                if name
            ]
            if not agent_data['home_tabs'] and agent_data['home_tab']:
                agent_data['home_tabs'] = [agent_data['home_tab']]

            # Get reports for this agent
            agent_reports = db.session.query(AgentReport).filter_by(agent_id=agent.id).order_by(AgentReport.display_order).all()
            agent_lineage_map = _fetch_lineage_map([ar.report_id for ar in agent_reports])
            agent_data['items'] = []
            for ar in agent_reports:
                nav_item = _serialize_report_nav_item(ar.report, agent_lineage_map.get(ar.report_id))
                if nav_item:
                    agent_data['items'].append(nav_item)

            # Get children (level 1)
            children = db.session.query(Agent).filter_by(parent_agent_id=agent.id, level=1).order_by(Agent.name).all()
            agent_data['children'] = []

            for child in children:
                child_data = child.to_dict()
                child_data['home_tab'] = normalize_home_tab(child_data.get('home_tab'))
                child_tabs = child_data.get('home_tabs') or []
                child_data['home_tabs'] = [
                    normalize_home_tab(name)
                    for name in child_tabs
                    if name
                ]
                if not child_data['home_tabs'] and child_data['home_tab']:
                    child_data['home_tabs'] = [child_data['home_tab']]

                # Get reports for child agent
                child_reports = db.session.query(AgentReport).filter_by(agent_id=child.id).order_by(AgentReport.display_order).all()
                child_lineage_map = _fetch_lineage_map([ar.report_id for ar in child_reports])
                child_data['items'] = []
                for ar in child_reports:
                    nav_item = _serialize_report_nav_item(ar.report, child_lineage_map.get(ar.report_id))
                    if nav_item:
                        child_data['items'].append(nav_item)

                # Get grandchildren (level 2)
                grandchildren = db.session.query(Agent).filter_by(parent_agent_id=child.id, level=2).order_by(Agent.name).all()
                child_data['grandchildren'] = []
                for gc in grandchildren:
                    gc_data = gc.to_dict()
                    gc_data['home_tab'] = normalize_home_tab(gc_data.get('home_tab'))
                    gc_tabs = gc_data.get('home_tabs') or []
                    gc_data['home_tabs'] = [
                        normalize_home_tab(name)
                        for name in gc_tabs
                        if name
                    ]
                    if not gc_data['home_tabs'] and gc_data['home_tab']:
                        gc_data['home_tabs'] = [gc_data['home_tab']]

                    # Get reports for grandchild agent
                    gc_reports = db.session.query(AgentReport).filter_by(agent_id=gc.id).order_by(AgentReport.display_order).all()
                    gc_lineage_map = _fetch_lineage_map([ar.report_id for ar in gc_reports])
                    gc_data['items'] = []
                    for ar in gc_reports:
                        nav_item = _serialize_report_nav_item(ar.report, gc_lineage_map.get(ar.report_id))
                        if nav_item:
                            gc_data['items'].append(nav_item)

                    child_data['grandchildren'].append(gc_data)

                agent_data['children'].append(child_data)

            if user.role == 'admin':
                agent_data['access_tags'] = sorted(access_map.get(agent.id, []))
                for child in agent_data.get('children', []):
                    child['access_tags'] = sorted(access_map.get(child.get('id'), []))
                    for grandchild in child.get('grandchildren', []):
                        grandchild['access_tags'] = sorted(access_map.get(grandchild.get('id'), []))

            result.append(agent_data)

        if user.role != 'admin':
            result = [agent for agent in result if _user_can_access_agent(user, agent['id'])]
            for agent in result:
                if agent.get('children'):
                    agent['children'] = [
                        child for child in agent['children']
                        if _user_can_access_agent(user, child['id'])
                    ]
                    for child in agent['children']:
                        if child.get('grandchildren'):
                            child['grandchildren'] = [
                                gc for gc in child['grandchildren']
                                if _user_can_access_agent(user, gc['id'])
                            ]

        return jsonify(result)

    except Exception as e:
        print(f"Error getting agents: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/auth/login', methods=['POST'])
def auth_login():
    payload = request.get_json(silent=True) or {}
    email = (payload.get('email') or '').strip().lower()
    password = payload.get('password') or ''
    if not email or not password:
        return jsonify({'error': 'Email and password are required'}), 400

    user = AppUser.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        return jsonify({'error': 'Invalid credentials'}), 401
    if not user.is_active:
        return jsonify({'error': 'Account disabled'}), 403

    token = _issue_auth_token(user)
    response = jsonify({'token': token, 'user': user.to_dict()})
    response.set_cookie('auth_token', token, httponly=True, samesite='Lax')
    return response


@app.route('/api/auth/me', methods=['GET'])
def auth_me():
    user, error = _require_login()
    if error:
        return error
    return jsonify({'user': user.to_dict()})


@app.route('/api/auth/logout', methods=['POST'])
def auth_logout():
    response = jsonify({'success': True})
    response.set_cookie('auth_token', '', expires=0)
    return response


@app.route('/api/admin/agents', methods=['GET'])
def admin_list_agents():
    admin_user, error = _require_admin()
    if error:
        return error

    agents = Agent.query.order_by(Agent.name).all()
    access_map = _get_agent_access_map()

    report_counts = dict(
        db.session.query(AgentReport.agent_id, func.count(AgentReport.report_id))
        .group_by(AgentReport.agent_id)
        .all()
    )
    caq_counts = dict(
        db.session.query(CAQ.agent_id, func.count(CAQ.id))
        .group_by(CAQ.agent_id)
        .all()
    )
    tile_counts = dict(
        db.session.query(DashboardTileV2.agent_id, func.count(DashboardTileV2.id))
        .group_by(DashboardTileV2.agent_id)
        .all()
    )
    last_ingested = dict(
        db.session.query(AgentReport.agent_id, func.max(Report.created_at))
        .join(Report, AgentReport.report_id == Report.id)
        .group_by(AgentReport.agent_id)
        .all()
    )

    agents_payload = []
    for agent in agents:
        tags = sorted(access_map.get(agent.id, []))
        last_dt = last_ingested.get(agent.id)
        agents_payload.append({
            'id': agent.id,
            'name': agent.name,
            'label': agent.label,
            'level': agent.level,
            'description': agent.description,
            'access_tags': tags,
            'report_count': int(report_counts.get(agent.id, 0)),
            'caq_count': int(caq_counts.get(agent.id, 0)),
            'tile_count': int(tile_counts.get(agent.id, 0)),
            'last_ingested_at': last_dt.isoformat() if last_dt else None,
        })

    tag_pool = {tag for tags in access_map.values() for tag in tags}
    for (tag_list,) in db.session.query(AppUser.access_tags).all():
        for tag in tag_list or []:
            tag_pool.add((tag or '').strip().lower())

    return jsonify({
        'agents': agents_payload,
        'available_tags': sorted(filter(None, tag_pool)),
    })


@app.route('/api/admin/agents/<int:agent_id>/access', methods=['PATCH'])
def admin_update_agent_access(agent_id):
    admin_user, error = _require_admin()
    if error:
        return error

    agent = db.session.get(Agent, agent_id)
    if not agent:
        return jsonify({'error': 'Agent not found'}), 404

    payload = request.get_json(silent=True) or {}
    access_tags = payload.get('access_tags')
    if not isinstance(access_tags, list):
        return jsonify({'error': 'access_tags must be a list of strings'}), 400

    updated_tags = _replace_agent_role_assignments(agent_id, access_tags, auto_commit=True)
    return jsonify({'agent_id': agent_id, 'access_tags': updated_tags})


@app.route('/api/admin/users', methods=['GET'])
def admin_list_users():
    admin_user, error = _require_admin()
    if error:
        return error

    users = AppUser.query.order_by(AppUser.email).all()
    return jsonify({
        'users': [user.to_dict() for user in users]
    })


@app.route('/api/admin/users/<int:user_id>/access', methods=['PATCH'])
def admin_update_user_access(user_id: int):
    admin_user, error = _require_admin()
    if error:
        return error

    user = db.session.get(AppUser, user_id)
    if not user:
        return jsonify({'error': 'User not found'}), 404

    payload = request.get_json(silent=True) or {}
    access_tags = payload.get('access_tags')
    if access_tags is not None:
        if not isinstance(access_tags, list):
            return jsonify({'error': 'access_tags must be a list of strings'}), 400
        cleaned = sorted({
            (tag or '').strip().lower()
            for tag in access_tags
            if (tag or '').strip()
        })
        user.access_tags = cleaned

    role_value = payload.get('role')
    if isinstance(role_value, str) and role_value.strip():
        normalized_role = role_value.strip().lower()
        if normalized_role not in ('admin', 'user'):
            return jsonify({'error': 'role must be "admin" or "user"'}), 400
        user.role = normalized_role

    is_active = payload.get('is_active')
    if is_active is not None:
        user.is_active = bool(is_active)

    db.session.commit()
    return jsonify({'user': user.to_dict()})


@app.route('/api/agents/<int:agent_id>', methods=['PATCH'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def update_agent(agent_id):
    """
    Update an agent's metadata, including home tab assignment.
    """
    try:
        user, error = _require_admin()
        if error:
            return error
        agent = db.session.get(Agent, agent_id)
        if not agent:
            return jsonify({"error": "Agent not found"}), 404

        user, error = _require_agent_access(agent_id)
        if error:
            return error

        user, error = _require_agent_access(agent_id)
        if error:
            return error

        user, error = _require_agent_access(agent_id)
        if error:
            return error

        user, error = _require_agent_access(agent_id)
        if error:
            return error

        payload = request.get_json(silent=True) or {}
        if not payload:
            return jsonify({"error": "No data provided"}), 400

        changes_applied = False
        assignment: Optional[AgentHomeTab] = None

        if "name" in payload:
            new_name = (payload.get("name") or "").strip()
            if not new_name:
                return jsonify({"error": "Agent name cannot be empty"}), 400

            new_slug = new_name.lower().replace(" ", "-")
            slug_conflict = db.session.query(Agent).filter(
                Agent.id != agent.id,
                Agent.label == new_slug
            ).first()

            if slug_conflict:
                return jsonify({"error": "Another agent already uses that name"}), 409

            agent.name = new_name
            agent.label = new_slug
            changes_applied = True

        if "description" in payload:
            agent.description = payload.get("description") or None
            changes_applied = True

        if "icon" in payload and payload["icon"]:
            agent.icon = payload["icon"]
            changes_applied = True

        if "system_prompt" in payload:
            system_prompt = payload.get("system_prompt")
            if system_prompt:
                agent.system_prompt = system_prompt
                changes_applied = True

        if any(key in payload for key in ("home_tab", "home_tab_order", "home_tab_agent_order")):
            tab_name = payload.get("home_tab")
            tab_order_raw = payload.get("home_tab_order")
            agent_order_raw = payload.get("home_tab_agent_order")

            tab_order_value: Optional[int] = None
            agent_order_value: Optional[int] = None

            try:
                if tab_order_raw is not None:
                    tab_order_value = int(tab_order_raw)
            except (TypeError, ValueError):
                return jsonify({"error": "home_tab_order must be an integer"}), 400

            try:
                if agent_order_raw is not None:
                    agent_order_value = int(agent_order_raw)
            except (TypeError, ValueError):
                return jsonify({"error": "home_tab_agent_order must be an integer"}), 400

            assignment = upsert_agent_home_tab(agent, tab_name, tab_order_value, agent_order_value)
            changes_applied = True

        if isinstance(payload.get("access_tags"), list):
            _replace_agent_role_assignments(agent.id, payload.get("access_tags"), auto_commit=False)
            changes_applied = True

        if not changes_applied:
            return jsonify({"message": "No changes applied", "agent": agent.to_dict()}), 200

        db.session.commit()

        if assignment is None:
            assignment = AgentHomeTab.query.filter_by(agent_uuid=agent.uuid).first()

        updated = agent.to_dict()
        if assignment:
            updated["home_tab"] = normalize_home_tab(assignment.tab_name)
            updated["home_tab_order"] = assignment.tab_order
            updated["home_tab_agent_order"] = assignment.agent_order
        else:
            updated["home_tab"] = normalize_home_tab(updated.get("home_tab"))

        existing_tabs = updated.get("home_tabs") or []
        normalized_tabs = [
            normalize_home_tab(name)
            for name in existing_tabs
            if name
        ]
        if assignment and assignment.tab_name:
            normalized_primary = normalize_home_tab(assignment.tab_name)
            if normalized_primary not in normalized_tabs:
                normalized_tabs.append(normalized_primary)
        elif updated.get("home_tab"):
            primary_name = normalize_home_tab(updated["home_tab"])
            if primary_name not in normalized_tabs:
                normalized_tabs.append(primary_name)

        updated["home_tabs"] = normalized_tabs

        return jsonify({"message": "Agent updated", "agent": updated}), 200

    except Exception as e:
        print(f"Error updating agent {agent_id}: {e}")
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/test-phase1')
def serve_test_page():
    """Serve Phase 1 API test page"""
    try:
        return send_from_directory('.', 'test_phase1_api.html')
    except Exception as e:
        print(f"Error serving test page: {e}")
        return jsonify({"error": "Test page not available"}), 404

@app.route('/sql_generation_test.html')
def serve_sql_test_page():
    """Serve SQL Generation test page"""
    try:
        return send_from_directory('.', 'sql_generation_test.html')
    except Exception as e:
        print(f"Error serving SQL test page: {e}")
        return jsonify({"error": "SQL test page not available"}), 404


@app.route('/')
def serve_index():
    """Serve the React app's index.html"""
    try:
        static_dir = os.path.join(project_root, 'frontend', 'build')
        return send_from_directory(static_dir, 'index.html')
    except Exception as e:
        print(f"Error serving index.html: {e}")
        return jsonify({"error": "Frontend not available"}), 404

@app.route('/<path:filename>')
def serve_static_files(filename):
    """Serve static files from React build"""
    try:
        static_dir = os.path.join(project_root, 'frontend', 'build')
        return send_from_directory(static_dir, filename)
    except Exception as e:
        # If file not found in static, serve index.html for client-side routing
        try:
            static_dir = os.path.join(project_root, 'frontend', 'build')
            return send_from_directory(static_dir, 'index.html')
        except:
            print(f"Error serving static file {filename}: {e}")
            return jsonify({"error": "File not found"}), 404

@app.route('/api/agents/<int:agent_id>', methods=['DELETE'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def delete_agent(agent_id):
    """
    
    Delete a Phase 1 agent and all associated data
    
    This will:
    1. Delete the agent record and all children (cascades)
    2. Delete associated reports from S3 
    3. Clean up vector collections
    4. Delete dashboard tiles, CAQs, etc.
    
    Returns:
        JSON response with deletion status
    """
    try:
        user, error = _require_admin()
        if error:
            return error
        from s3_utils import delete_file_from_s3, S3_BUCKET
        from pgvector_store import get_db_connection
        
        agent = Agent.query.get(agent_id)
        if not agent:
            return jsonify({"error": "Agent not found"}), 404
        
        agent_name = agent.name
        
        # Collect all agent IDs (including children) for cleanup
        all_agent_ids = [agent.id]
        for child in agent.children:
            all_agent_ids.append(child.id)
            for grandchild in child.children:
                all_agent_ids.append(grandchild.id)
        
        # Step 1: Delete S3 files for all reports across all agent levels
        s3_cleanup_results = []
        for aid in all_agent_ids:
            agent_reports = AgentReport.query.filter_by(agent_id=aid).all()
            for ar in agent_reports:
                report = ar.report
                if not report:
                    s3_cleanup_results.append(f"?? Missing report record for agent_report ({ar.agent_id}, {ar.report_id})")
                    continue
                if report.s3_key and report.s3_bucket:
                    try:
                        delete_result = delete_file_from_s3(report.s3_key, report.s3_bucket)
                        if delete_result.get('success'):
                            s3_cleanup_results.append(f"? S3: {report.s3_key}")
                        else:
                            s3_cleanup_results.append(f"?? S3 failed: {report.s3_key}")
                    except Exception as e:
                        s3_cleanup_results.append(f"? S3 error: {report.s3_key} - {str(e)}")
        
        # Step 2: Clean up vector collections
        vector_cleanup_results = []
        try:
            conn = get_db_connection()
            with conn.cursor() as cur:
                for aid in all_agent_ids:
                    agent_reports = AgentReport.query.filter_by(agent_id=aid).all()
                    for ar in agent_reports:
                        report = ar.report
                        if not report:
                            vector_cleanup_results.append(f"?? Missing report record for agent_report ({ar.agent_id}, {ar.report_id})")
                            continue
                        if report.vector_collection_name:
                            cur.execute(
                                "DELETE FROM documents WHERE collection_name = %s",
                                (report.vector_collection_name,)
                            )
                            deleted_docs = cur.rowcount
                            if deleted_docs > 0:
                                vector_cleanup_results.append(f"? Vector: {report.vector_collection_name} ({deleted_docs} docs)")
                conn.commit()
                conn.close()
        except Exception as e:
            vector_cleanup_results.append(f"? Vector cleanup error: {str(e)}")
        
        # Step 3: Delete the agent (cascades to children, reports, tiles, CAQs)
        db.session.delete(agent)
        db.session.commit()
        
        return jsonify({
            "success": True,
            "message": f"Agent '{agent_name}' and all associated data deleted successfully",
            "deleted_items": {
                "agent_hierarchy": f"Agent + {len(all_agent_ids)-1} children/grandchildren",
                "s3_cleanup": s3_cleanup_results,
                "vector_cleanup": vector_cleanup_results
            }
        }), 200
        
    except Exception as e:
        db.session.rollback()
        print(f"Error deleting agent {agent_id}: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({
            "success": False,
            "error": f"Failed to delete agent: {str(e)}"
        }), 500


# ===== SEMANTIC SIMILARITY SEARCH API ENDPOINTS =====

@app.route('/api/datasets/<int:dataset_id>/search-values', methods=['POST'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def search_values_in_dataset(dataset_id):
    """
    Search for semantically similar values in a specific column using vector similarity.

    Args:
        dataset_id: ID of the dataset to search in

    POST body:
        {
            "query": "search query text",
            "column_name": "name of column to search in",
            "top_k": 5,
            "similarity_threshold": 0.3
        }

    Returns:
        {
            "results": [
                {
                    "value": "found value",
                    "frequency": 10,
                    "similarity_score": 0.85,
                    "match_percentage": 85.0
                },
                ...
            ],
            "query": "original search query",
            "column_name": "searched column",
            "total_results": 3
        }
    """
    try:
        from sql_generation.value_vectorizer import search_similar_values
        from pgvector_store import get_db_connection

        data = request.get_json(force=True) or {}

        query = data.get('query', '').strip()
        column_name = data.get('column_name', '').strip()
        top_k = data.get('top_k', 5)
        similarity_threshold = data.get('similarity_threshold', 0.3)

        if not query:
            return jsonify({"error": "query parameter is required"}), 400

        if not column_name:
            return jsonify({"error": "column_name parameter is required"}), 400

        # Get database connection
        conn = get_db_connection()

        # Search for similar values
        results = search_similar_values(
            dataset_id=dataset_id,
            column_name=column_name,
            search_value=query,
            db_connection=conn,
            top_k=top_k,
            similarity_threshold=similarity_threshold
        )

        conn.close()

        return jsonify({
            "results": results,
            "query": query,
            "column_name": column_name,
            "total_results": len(results),
            "dataset_id": dataset_id
        }), 200

    except Exception as e:
        print(f"Error in search_values_in_dataset: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/datasets/<int:dataset_id>/search-all-columns', methods=['POST'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def search_all_columns_in_dataset(dataset_id):
    """
    Search for semantically similar values across all vectorized columns in a dataset.

    Args:
        dataset_id: ID of the dataset to search in

    POST body:
        {
            "query": "search query text",
            "top_k": 10,
            "similarity_threshold": 0.3
        }

    Returns:
        {
            "results": {
                "storeid": [
                    {
                        "value": "store123",
                        "frequency": 5,
                        "similarity_score": 0.95,
                        "match_percentage": 95.0
                    }
                ],
                "storetype": [
                    {
                        "value": "retail",
                        "frequency": 15,
                        "similarity_score": 0.87,
                        "match_percentage": 87.0
                    }
                ]
            },
            "query": "original search query",
            "total_columns_searched": 2,
            "total_results": 5
        }
    """
    try:
        from sql_generation.value_vectorizer import search_across_all_columns
        from pgvector_store import get_db_connection

        data = request.get_json(force=True) or {}

        query = data.get('query', '').strip()
        top_k = data.get('top_k', 10)
        similarity_threshold = data.get('similarity_threshold', 0.3)

        if not query:
            return jsonify({"error": "query parameter is required"}), 400

        # Get database connection
        conn = get_db_connection()

        # Search across all columns
        results = search_across_all_columns(
            dataset_id=dataset_id,
            search_query=query,
            db_connection=conn,
            top_k=top_k,
            similarity_threshold=similarity_threshold
        )

        conn.close()

        # Calculate totals
        total_results = sum(len(col_results) for col_results in results.values())

        return jsonify({
            "results": results,
            "query": query,
            "total_columns_searched": len(results),
            "total_results": total_results,
            "dataset_id": dataset_id
        }), 200

    except Exception as e:
        print(f"Error in search_all_columns_in_dataset: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/datasets/<int:dataset_id>/vectorized-columns', methods=['GET'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def get_vectorized_columns_info(dataset_id):
    """
    Get information about all vectorized columns in a dataset.

    Args:
        dataset_id: ID of the dataset

    Returns:
        {
            "columns": {
                "storeid": {
                    "column_name": "storeid",
                    "unique_vectorized_values": 5,
                    "total_occurrences": 20,
                    "max_frequency": 8,
                    "min_frequency": 1,
                    "avg_frequency": 4.0
                },
                ...
            },
            "dataset_id": 14,
            "total_columns": 2
        }
    """
    try:
        from sql_generation.value_vectorizer import get_vectorized_columns_info
        from pgvector_store import get_db_connection

        # Get database connection
        conn = get_db_connection()

        # Get vectorized columns info
        columns_info = get_vectorized_columns_info(dataset_id, conn)

        conn.close()

        return jsonify({
            "columns": columns_info,
            "dataset_id": dataset_id,
            "total_columns": len(columns_info)
        }), 200

    except Exception as e:
        print(f"Error in get_vectorized_columns_info: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route('/api/datasets/<int:dataset_id>/columns/<column_name>/values', methods=['GET'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def get_column_values(dataset_id, column_name):
    """
    Get sample values from a vectorized column.

    Args:
        dataset_id: ID of the dataset
        column_name: Name of the column

    Query parameters:
        - limit: Maximum number of values (default: 50)
        - order_by: Sort order ('frequency' or 'value', default: 'frequency')

    Returns:
        {
            "values": [
                {
                    "value": "store123",
                    "frequency": 8
                },
                ...
            ],
            "column_name": "storeid",
            "dataset_id": 14,
            "total_values": 5
        }
    """
    try:
        from sql_generation.value_vectorizer import get_column_value_samples
        from pgvector_store import get_db_connection

        limit = request.args.get('limit', 50, type=int)
        order_by = request.args.get('order_by', 'frequency')

        if order_by not in ['frequency', 'value']:
            return jsonify({"error": "order_by must be 'frequency' or 'value'"}), 400

        # Get database connection
        conn = get_db_connection()

        # Get column value samples
        values = get_column_value_samples(
            dataset_id=dataset_id,
            column_name=column_name,
            db_connection=conn,
            limit=limit,
            order_by=order_by
        )

        conn.close()

        return jsonify({
            "values": values,
            "column_name": column_name,
            "dataset_id": dataset_id,
            "total_values": len(values)
        }), 200

    except Exception as e:
        print(f"Error in get_column_values: {str(e)}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


def _parse_bool_field(value: Any, default: bool = False) -> bool:
    """Parse common truthy/falsy values from requests or environment."""
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y"}
    return default


def _parse_int_field(
    value: Any,
    default: int = 0,
    *,
    minimum: Optional[int] = None,
    maximum: Optional[int] = None,
) -> int:
    """Parse ints from query/form payloads with simple clamping."""
    result = default
    if value is None:
        result = default
    elif isinstance(value, bool):
        result = int(value)
    elif isinstance(value, (int, float)):
        result = int(value)
    elif isinstance(value, str):
        stripped = value.strip()
        if stripped:
            try:
                result = int(float(stripped))
            except ValueError:
                result = default
        else:
            result = default
    else:
        result = default

    if minimum is not None:
        result = max(minimum, result)
    if maximum is not None:
        result = min(maximum, result)
    return result


def _slugify_value(value: str, default: str = "dataset") -> str:
    """Create a simple slug that is safe for filenames and identifiers."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", (value or "").strip().lower()).strip("-")
    return cleaned or default


def _generate_unique_agent_identity(base_name: str) -> Tuple[str, str]:
    """
    Generate a unique (name, slug) pair for a new agent.

    If either the display name or slug already exists, append a numeric suffix
    until both become unique.
    """
    candidate_name = (base_name or "SAP Agent").strip() or "SAP Agent"
    base_slug = _slugify_dash(candidate_name)
    if not base_slug:
        base_slug = "sap-agent"

    candidate_slug = base_slug
    counter = 2

    existing_name = Agent.query.filter_by(name=candidate_name).first()
    existing_slug = Agent.query.filter_by(label=candidate_slug).first()

    while existing_name or existing_slug:
        candidate_name = f"{base_name.strip() or 'SAP Agent'} ({counter})"
        candidate_slug = f"{base_slug}-{counter}"
        counter += 1
        existing_name = Agent.query.filter_by(name=candidate_name).first()
        existing_slug = Agent.query.filter_by(label=candidate_slug).first()

    return candidate_name, candidate_slug


def _escape_odata_string(value: str) -> str:
    """Escape single quotes for usage inside OData string literals."""
    return (value or "").replace("'", "''")


def _quote_with_dollar(
    value: str,
    safe: str = "/",
    encoding: Optional[str] = None,
    errors: Optional[str] = None,
) -> str:
    """URL quote helper that keeps the dollar sign unescaped."""
    safe_chars = safe + "$"
    return quote(value, safe=safe_chars, encoding=encoding, errors=errors)


APP_XML_NS = "{http://www.w3.org/2007/app}"
ATOM_XML_NS = "{http://www.w3.org/2005/Atom}"
SAP_XML_NS = "{http://www.sap.com/Protocols/SAPData}"


def _parse_boolish(value: Optional[Any]) -> Optional[bool]:
    """Best-effort conversion from various truthy/falsy encodings to bools."""
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if not text:
        return None
    if text in {"1", "true", "yes", "y"}:
        return True
    if text in {"0", "false", "no", "n"}:
        return False
    return None


def _parse_service_document_collections(payload: bytes) -> List[Dict[str, Any]]:
    """Extract collection metadata from an SAP service document."""
    if not payload:
        return []
    try:
        root = ET.fromstring(payload)
    except ET.ParseError:
        return []

    collections: List[Dict[str, Any]] = []
    for collection in root.findall(f".//{APP_XML_NS}collection"):
        href = (collection.attrib.get("href") or "").strip()
        if not href:
            continue

        entry: Dict[str, Any] = {
            "ID": href,
            "Href": href,
        }

        title_elem = collection.find(f"{ATOM_XML_NS}title")
        if title_elem is not None and title_elem.text:
            entry["Title"] = title_elem.text.strip()

        member_title_elem = collection.find(f"{SAP_XML_NS}member-title")
        if member_title_elem is not None and member_title_elem.text:
            entry["MemberTitle"] = member_title_elem.text.strip()

        sap_attrs = {
            "Creatable": collection.attrib.get(f"{SAP_XML_NS}creatable"),
            "Updatable": collection.attrib.get(f"{SAP_XML_NS}updatable"),
            "Deletable": collection.attrib.get(f"{SAP_XML_NS}deletable"),
            "Searchable": collection.attrib.get(f"{SAP_XML_NS}searchable"),
            "Pageable": collection.attrib.get(f"{SAP_XML_NS}pageable"),
            "Addressable": collection.attrib.get(f"{SAP_XML_NS}addressable"),
            "RequiresFilter": collection.attrib.get(f"{SAP_XML_NS}requires-filter"),
            "ContentVersion": collection.attrib.get(f"{SAP_XML_NS}content-version"),
        }
        for key, raw in sap_attrs.items():
            parsed = _parse_boolish(raw) if key != "ContentVersion" else raw
            if parsed is not None:
                entry[key] = parsed

        collections.append(entry)

    return collections


def _merge_entity_set_metadata(
    catalog_entries: Optional[List[Dict[str, Any]]],
    service_doc_entries: Optional[List[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    """
    Merge entity-set information from the SAP catalog and the service document.

    The catalog feed provides technical metadata (SrvIdentifier, Description, ...)
    but the service document contains the canonical entity-set names and SAP-specific
    annotations (e.g. requires-filter). Combining them gives the frontend both views.
    """
    catalog_entries = catalog_entries or []
    service_doc_entries = service_doc_entries or []

    if not catalog_entries:
        merged: List[Dict[str, Any]] = []
        for entry in service_doc_entries:
            description = (
                entry.get("Title")
                or entry.get("MemberTitle")
                or entry.get("ID")
                or ""
            )
            merged.append(
                {
                    **entry,
                    "Description": description,
                }
            )
        return merged

    doc_lookup: Dict[str, Dict[str, Any]] = {
        (entry.get("ID") or "").strip().lower(): entry
        for entry in service_doc_entries
        if entry.get("ID")
    }
    matched_doc_keys: Set[str] = set()

    merged_entries: List[Dict[str, Any]] = []
    for entry in catalog_entries:
        raw_id = (entry.get("ID") or entry.get("Name") or "").strip()
        doc_match = doc_lookup.get(raw_id.lower())

        canonical_id = doc_match.get("ID") if doc_match else raw_id
        description = (
            (entry.get("Description") or "").strip()
            or (doc_match.get("Title") if doc_match else "")
            or (doc_match.get("MemberTitle") if doc_match else "")
            or canonical_id
        )

        merged: Dict[str, Any] = {
            "ID": canonical_id,
            "CanonicalID": canonical_id,
            "Description": description,
            "SrvIdentifier": entry.get("SrvIdentifier"),
            "TechnicalServiceName": entry.get("TechnicalServiceName"),
            "TechnicalServiceVersion": entry.get("TechnicalServiceVersion"),
            "SourceID": raw_id if raw_id and raw_id != canonical_id else None,
        }

        if doc_match:
            merged["Title"] = doc_match.get("Title")
            merged["MemberTitle"] = doc_match.get("MemberTitle")
            merged["Href"] = doc_match.get("Href")
            matched_doc_keys.add((doc_match.get("ID") or "").strip().lower())

            for boolean_field in (
                "Creatable",
                "Updatable",
                "Deletable",
                "Searchable",
                "Pageable",
                "Addressable",
                "RequiresFilter",
            ):
                if doc_match.get(boolean_field) is not None:
                    merged[boolean_field] = doc_match[boolean_field]

            if doc_match.get("ContentVersion") is not None:
                merged["ContentVersion"] = doc_match["ContentVersion"]

        merged_entries.append(merged)

    for doc_key, doc_entry in doc_lookup.items():
        if not doc_entry or doc_key in matched_doc_keys:
            continue
        description = (
            doc_entry.get("Title")
            or doc_entry.get("MemberTitle")
            or doc_entry.get("ID")
            or ""
        )
        merged_entries.append(
            {
                **doc_entry,
                "ID": doc_entry.get("ID"),
                "CanonicalID": doc_entry.get("ID"),
                "Description": description,
                "SrvIdentifier": None,
                "TechnicalServiceName": None,
                "TechnicalServiceVersion": None,
                "SourceID": None,
            }
        )

    return merged_entries


def _build_sap_client_from_payload(payload: Dict[str, Any]) -> SAPODataClient:
    """
    Build a configured SAP OData client using request overrides when provided.

    Payload keys (all optional):
        - base_url / sap_base_url
        - username / sap_username
        - password / sap_password
        - verify_ssl
    """
    base_url = (
        payload.get('base_url')
        or payload.get('sap_base_url')
        or os.getenv('SAP_ODATA_BASE_URL')
    )
    username = (
        payload.get('username')
        or payload.get('sap_username')
        or os.getenv('SAP_ODATA_USERNAME')
    )
    password = (
        payload.get('password')
        or payload.get('sap_password')
        or os.getenv('SAP_ODATA_PASSWORD')
    )

    verify_default = _parse_bool_field(os.getenv('SAP_ODATA_VERIFY_SSL'), default=False)
    if 'verify_ssl' in payload:
        verify_ssl = _parse_bool_field(payload.get('verify_ssl'), default=verify_default)
    else:
        verify_ssl = verify_default

    if not base_url or not username or not password:
        raise SAPODataClientError(
            "Missing SAP OData configuration. Provide base_url, username, and password "
            "in the request body or set the SAP_ODATA_* environment variables."
        )

    config = SAPODataConfig(
        base_url=base_url,
        username=username,
        password=password,
        verify_ssl=verify_ssl,
    )
    return SAPODataClient(config)


def _sync_agents_primary_key_sequence() -> None:
    """
    Ensure the PostgreSQL sequence backing agents.id is aligned with table data.

    Some legacy migrations leave the sequence behind the current max(id),
    which surfaces as duplicate key violations when inserting new agents.
    """
    try:
        db.session.execute(text("""
            SELECT setval(
                pg_get_serial_sequence('agents', 'id'),
                COALESCE((SELECT MAX(id) FROM agents), 0) + 1,
                false
            )
        """))
        db.session.commit()
    except Exception as exc:  # pragma: no cover - defensive guard
        db.session.rollback()
        print(f"[sap-odata] Failed to sync agents.id sequence: {exc}")


@app.route('/api/integrations/sap/odata/fetch', methods=['POST'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def fetch_sap_odata_feed():
    """
    Fetch data from an SAP OData feed.

    Expected JSON payload:
        {
            "resource_path": "sap/opu/odata/sap/ZXI_ROLE_VALID_SRV/ZXI_ROLE_VALID",
            "params": {"$format": "xml"},
            "limit": 50,
            "return_full_dataset": false,
            "return_csv": false
        }
    """
    payload = request.get_json(force=True) or {}
    resource_path = payload.get('resource_path') or payload.get('endpoint')

    if not resource_path:
        return jsonify({"error": "resource_path is required"}), 400

    params = payload.get('params') or payload.get('query_params') or {}
    if not isinstance(params, dict):
        params = {}

    limit_value = payload.get('limit')
    try:
        limit = int(limit_value) if limit_value is not None else 50
    except (TypeError, ValueError):
        return jsonify({"error": "limit must be an integer"}), 400

    return_full = _parse_bool_field(payload.get('return_full_dataset'), default=False)
    include_csv = _parse_bool_field(payload.get('return_csv'), default=False)

    try:
        client = _build_sap_client_from_payload(payload)
        if return_full:
            entries = client.fetch_feed_all(resource_path, params=params)
        else:
            entries = client.fetch_feed(resource_path, params=params)
    except SAPODataClientError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:  # pragma: no cover - defensive logging
        print(f"[sap-odata] fetch error: {exc}")
        traceback.print_exc()
        return jsonify({"error": str(exc)}), 500

    total_count = len(entries)
    if not return_full and limit is not None:
        sample_entries = entries[:limit]
        truncated = total_count > limit
    else:
        sample_entries = entries
        truncated = False

    response: Dict[str, Any] = {
        "success": True,
        "resource_path": resource_path,
        "params": params,
        "count": total_count,
        "truncated": truncated,
        "sample_limit": None if return_full else limit,
        "entries": sample_entries,
    }

    columns: List[str] = []
    if sample_entries:
        columns = list(sample_entries[0].keys())
    elif entries:
        columns = list(entries[0].keys())
    response["columns"] = columns

    if include_csv and entries:
        try:
            import pandas as pd  # pylint: disable=import-outside-toplevel
            import base64  # pylint: disable=import-outside-toplevel

            csv_bytes = pd.DataFrame(entries).to_csv(index=False).encode("utf-8")
            response["csv_base64"] = base64.b64encode(csv_bytes).decode("ascii")
        except Exception as exc:  # pragma: no cover - conversion failure fallback
            response["csv_error"] = f"Failed to convert to CSV: {exc}"

    return jsonify(response), 200


@app.route('/api/integrations/sap/odata/role-services', methods=['POST'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def fetch_role_scoped_services():
    """
    Fetch services available for a specific SAP role using ScopedServiceCollection.

    Payload:
        {
            "role_name": "/AIF/ADMINISTRATOR",
            "resource_path": "sap/opu/odata/IWFND/CATALOGSERVICE;v=2/ScopedServiceCollection",
            "top": 50,
            "params": {...}  # optional extra query params
        }
    """
    payload = request.get_json(force=True) or {}
    role_name = (payload.get('role_name') or "").strip()

    if not role_name:
        return jsonify({"error": "role_name is required"}), 400

    override_role_service = payload.get('role_service_resource_path')
    services_path = override_role_service or payload.get('resource_path') or "sap/opu/odata/IWFND/CATALOGSERVICE;v=2/ScopedServiceCollection"
    extra_params = payload.get('params') or {}

    if not isinstance(extra_params, dict):
        return jsonify({"error": "params must be an object"}), 400

    top_value = payload.get('top')
    filter_fragment = extra_params.get('$filter')

    escaped_role = _escape_odata_string(role_name)
    role_column = payload.get('role_column') or ('Role_Name' if override_role_service else 'RoleName')
    role_filter = f"{role_column} eq '{escaped_role}'"
    combined_filter = f"({filter_fragment}) and {role_filter}" if filter_fragment else role_filter

    combined_params: Dict[str, str] = {}
    for key, value in extra_params.items():
        if value is None:
            continue
        combined_params[str(key)] = str(value)
    combined_params['$filter'] = combined_filter

    if top_value is not None:
        try:
            top_int = int(top_value)
            if top_int > 0:
                combined_params['$top'] = str(top_int)
        except (TypeError, ValueError):
            return jsonify({"error": "top must be an integer"}), 400

    resource_with_query = services_path
    if combined_params:
        query_string = urlencode(combined_params, doseq=True, quote_via=_quote_with_dollar)
        separator = '&' if '?' in services_path else '?'
        resource_with_query = f"{services_path}{separator}{query_string}"
    try:
        client = _build_sap_client_from_payload(payload)
        url = client._build_url(resource_with_query)
        headers = dict(client._session.headers)
        headers["Accept"] = "*/*"
        response = requests.get(
            url,
            auth=(client.config.username, client.config.password),
            verify=client.config.verify_ssl,
            headers=headers,
        )
        if response.status_code >= 400:
            snippet = response.text[:200]
            raise SAPODataClientError(
                f"SAP OData request to {url} failed ({response.status_code}): {snippet}"
            )
        entries = client._parse_atom_feed(response.content)
        if override_role_service:
            service_field = payload.get('service_column') or 'service'
            desc_field = payload.get('role_desc_column') or 'Role_Desc'
            normalized = []
            for entry in entries:
                service_id = entry.get(service_field)
                if not service_id:
                    continue
                normalized.append({
                    "Role_Name": entry.get(role_column),
                    "Service": service_id,
                    "Role_Desc": entry.get(desc_field),
                })
            entries = normalized
    except SAPODataClientError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:  # pragma: no cover - defensive logging
        print(f"[sap-odata] role services fetch error: {exc}")
        traceback.print_exc()
        return jsonify({"error": str(exc)}), 500

    columns = list(entries[0].keys()) if entries else []

    return jsonify({
        "success": True,
        "role_name": role_name,
        "resource_path": resource_with_query,
        "count": len(entries),
        "entries": entries,
        "columns": columns
    }), 200


@app.route('/api/integrations/sap/odata/service-entity-sets', methods=['POST'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def fetch_service_entity_sets():
    """
    Fetch entity sets for a specific SAP OData service.

    Payload:
        {
            "service_id": "ZINV_HL_OVP_MASTER_0001",
            "services_collection_path": "sap/opu/odata/IWFND/CATALOGSERVICE;v=2/ServiceCollection",
            "params": {...}  # optional query parameters
        }
    """
    payload = request.get_json(force=True) or {}
    service_id = (payload.get('service_id') or "").strip()

    if not service_id:
        return jsonify({"error": "service_id is required"}), 400

    services_collection_path = (
        payload.get('services_collection_path')
        or "sap/opu/odata/IWFND/CATALOGSERVICE;v=2/ServiceCollection"
    )

    extra_params = payload.get('params') or {}
    if not isinstance(extra_params, dict):
        return jsonify({"error": "params must be an object"}), 400

    encoded_id = quote(service_id, safe="")
    resource_path = f"{services_collection_path}('{encoded_id}')/EntitySets"

    query_params = {**extra_params}
    query_params.setdefault('$format', 'xml')

    catalog_entries: List[Dict[str, Any]] = []
    service_doc_entries: List[Dict[str, Any]] = []
    catalog_error: Optional[str] = None
    service_doc_error: Optional[str] = None
    service_url = (payload.get('service_url') or "").strip()
    metadata_url = (payload.get('metadata_url') or "").strip()

    try:
        client = _build_sap_client_from_payload(payload)

        # Fetch catalog metadata for the service (EntitySets feed).
        try:
            catalog_entries = client.fetch_feed(resource_path, params=query_params)
        except SAPODataClientError as exc:
            catalog_error = str(exc)

        # Fetch full service details to determine canonical entity-set names.
        if not service_url or not metadata_url or catalog_error:
            filter_id = service_id.replace("'", "''")
            try:
                service_details = client.fetch_feed(
                    services_collection_path,
                    params={
                        '$format': 'xml',
                        '$filter': f"ID eq '{filter_id}'",
                    },
                )
            except SAPODataClientError:
                service_details = []

            if service_details:
                selected_service = service_details[0]
                if not service_url:
                    service_url = (selected_service.get('ServiceUrl') or "").strip()
                if not metadata_url:
                    metadata_url = (selected_service.get('MetadataUrl') or "").strip()

        if service_url:
            try:
                service_doc_response = client._request(
                    "GET",
                    service_url,
                    headers={
                        "Accept": "application/atomsvc+xml,application/xml;q=0.9,*/*;q=0.8"
                    },
                )
                service_doc_entries = _parse_service_document_collections(
                    service_doc_response.content
                )
            except SAPODataClientError as exc:
                service_doc_error = str(exc)
            except Exception as exc:  # pragma: no cover - defensive logging
                service_doc_error = str(exc)
                print(f"[sap-odata] service document parse error: {exc}")
                traceback.print_exc()

    except SAPODataClientError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:  # pragma: no cover - defensive logging
        print(f"[sap-odata] service entity sets error: {exc}")
        traceback.print_exc()
        return jsonify({"error": str(exc)}), 500

    entries = _merge_entity_set_metadata(catalog_entries, service_doc_entries)

    if not entries and catalog_error and not service_doc_entries:
        return jsonify({"error": catalog_error}), 400

    columns: List[str] = []
    if entries:
        column_keys = set()
        for entry in entries:
            column_keys.update(entry.keys())
        columns = sorted(column_keys)

    response_payload: Dict[str, Any] = {
        "success": True,
        "service_id": service_id,
        "resource_path": resource_path,
        "count": len(entries),
        "entries": entries,
        "columns": columns,
    }
    if service_url:
        response_payload["service_url"] = service_url
    if metadata_url:
        response_payload["metadata_url"] = metadata_url
    if catalog_error and entries:
        response_payload["catalog_warning"] = catalog_error
    if service_doc_error:
        response_payload["service_document_warning"] = service_doc_error

    return jsonify(response_payload), 200


@app.route('/api/integrations/sap/odata/ingest', methods=['POST'])
@cross_origin(origin='http://localhost:3000', supports_credentials=True)
def ingest_sap_odata_feed():
    """
    Fetch an SAP OData feed and register it as a dataset for an agent.

    Required JSON payload:
        {
            "resource_path": "sap/opu/odata/sap/ZXI_ROLE_VALID_SRV/ZXI_ROLE_VALID",
            "agent_label": "SAP Role Explorer"
        }

    Optional keys:
        - params: dict of query string parameters
        - row_limit: integer (slice feed before storage)
        - report_title, report_description, filename
        - chunk_size: integer chunking size for ingestion
        - verify_ssl, base_url, username, password overrides
    """
    payload = request.get_json(force=True) or {}
    _builder_user, error = _require_agent_builder()
    if error:
        return error
    resource_path = payload.get('resource_path') or payload.get('endpoint')
    agent_label = (payload.get('agent_label') or '').strip()

    if not resource_path:
        return jsonify({"error": "resource_path is required"}), 400
    if not agent_label:
        return jsonify({"error": "agent_label is required"}), 400

    params = payload.get('params') or payload.get('query_params') or {}
    if not isinstance(params, dict):
        params = {}

    metadata = payload.get('metadata') or {}
    if not isinstance(metadata, dict):
        metadata = {}
    entity_set_id = (metadata.get('entity_set_id') or "").strip()
    service_id = (metadata.get('service_id') or "").strip()
    service_url = (metadata.get('service_url') or "").strip()
    entity_set_label = (
        metadata.get('entity_set_label')
        or metadata.get('canonical_entity_set')
        or entity_set_id
    )
    entity_set_label = (entity_set_label or "").strip()

    row_limit_value = payload.get('row_limit')
    try:
        row_limit = int(row_limit_value) if row_limit_value is not None else None
    except (TypeError, ValueError):
        return jsonify({"error": "row_limit must be an integer"}), 400

    chunk_size_value = payload.get('chunk_size')
    try:
        chunk_size = max(1, int(chunk_size_value)) if chunk_size_value is not None else 3
    except (TypeError, ValueError):
        return jsonify({"error": "chunk_size must be an integer"}), 400

    processing_summary: Dict[str, Any] = {}
    overall_start = time.perf_counter()

    try:
        client = _build_sap_client_from_payload(payload)
        fetch_start = time.perf_counter()
        entries = client.fetch_feed(resource_path, params=params)
        processing_summary["fetch_ms"] = round((time.perf_counter() - fetch_start) * 1000, 2)
    except SAPODataClientError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:  # pragma: no cover - defensive logging
        print(f"[sap-odata] ingest fetch error: {exc}")
        traceback.print_exc()
        return jsonify({"error": str(exc)}), 500

    if row_limit:
        entries = entries[:row_limit]

    if not entries:
        return jsonify({"error": "No data returned from SAP OData feed"}), 400

    serialization_start = time.perf_counter()

    column_names: List[str] = []
    seen_columns: Set[str] = set()
    normalized_entries: List[Dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            normalized_entries.append({"value": entry})
            continue

        for key in entry.keys():
            if key not in seen_columns:
                seen_columns.add(key)
                column_names.append(key)
        normalized_entries.append(entry)

    if not column_names and normalized_entries:
        first_entry = normalized_entries[0]
        if isinstance(first_entry, dict) and first_entry:
            column_names = list(first_entry.keys())

    if not column_names:
        column_names = ["value"]
        normalized_entries = [{"value": entry} for entry in entries]

    csv_buffer = io.StringIO()
    writer = csv.DictWriter(csv_buffer, fieldnames=column_names, extrasaction='ignore')
    writer.writeheader()
    for entry in normalized_entries:
        row: Dict[str, Any] = {}
        for col in column_names:
            value = entry.get(col) if isinstance(entry, dict) else None
            row[col] = "" if value is None else value
        writer.writerow(row)

    csv_bytes = csv_buffer.getvalue().encode("utf-8")
    csv_buffer.close()
    entries = normalized_entries
    processing_summary["serialization_ms"] = round((time.perf_counter() - serialization_start) * 1000, 2)
    file_hash = hashlib.sha256(csv_bytes).hexdigest()

    target_agent_id_raw = payload.get('agent_id')
    agent: Optional[Agent] = None

    if target_agent_id_raw is not None:
        try:
            target_agent_id = int(target_agent_id_raw)
        except (TypeError, ValueError):
            return jsonify({"error": "agent_id must be an integer"}), 400

        agent = db.session.get(Agent, target_agent_id)
        if not agent:
            return jsonify({"error": f"Agent {target_agent_id} not found"}), 404
        create_new_agent = False
        base_agent_name = agent.name
    else:
        create_new_agent = _parse_bool_field(payload.get('create_new_agent'), default=True)
        base_agent_name = agent_label or "SAP Agent"
        if not create_new_agent:
            agent = Agent.query.filter_by(name=base_agent_name).first()

    if agent is None:
        unique_name, unique_slug = _generate_unique_agent_identity(base_agent_name)
        agent_level_raw = payload.get('agent_level')
        try:
            agent_level_value = int(agent_level_raw) if agent_level_raw is not None else 0
        except (TypeError, ValueError):
            agent_level_value = 0

        agent_payload = {
            "name": unique_name,
            "label": unique_slug,
            "icon": payload.get('agent_icon') or 'Database',
            "description": payload.get('agent_description') or f"SAP OData feed sourced from {resource_path}",
            "system_prompt": payload.get('system_prompt')
            or payload.get('user_prompt')
            or f"You are a helpful assistant that answers questions using SAP OData feed '{resource_path}'.",
            "level": agent_level_value,
        }
        agent = Agent(**agent_payload)
        try:
            db.session.add(agent)
            db.session.commit()
            db.session.refresh(agent)
        except IntegrityError:
            db.session.rollback()
            _sync_agents_primary_key_sequence()
            agent = Agent.query.filter_by(label=unique_slug).first()
            if not agent:
                agent = Agent(**agent_payload)
                db.session.add(agent)
                db.session.commit()
                db.session.refresh(agent)
        create_new_agent = True
        base_agent_name = agent.name

    agent_label = agent.name

    desired_home_tab = payload.get('home_tab')
    if desired_home_tab or create_new_agent:
        upsert_agent_home_tab(agent, desired_home_tab or "General")
        db.session.commit()

    report_title = payload.get('report_title') or payload.get('title')
    if not report_title:
        if entity_set_label:
            report_title = entity_set_label
        else:
            resource_title = _slugify_value(resource_path).replace("-", " ").title()
            report_title = resource_title

    if entity_set_label:
        safe_resource_slug = _slugify_value(entity_set_label, default="sap-odata")
    else:
        safe_resource_slug = _slugify_value(resource_path, default="sap-odata")
    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    if payload.get('filename'):
        filename = payload['filename']
    else:
        if entity_set_label:
            sanitized_entity_name = re.sub(r"[^A-Za-z0-9._-]+", "_", entity_set_label).strip("_")
            if not sanitized_entity_name:
                sanitized_entity_name = safe_resource_slug
            filename = f"{sanitized_entity_name}.csv"
        else:
            filename = f"{safe_resource_slug}-{timestamp}.csv"
    filename = filename.replace("\\", "/").split("/")[-1]
    if not filename.lower().endswith(".csv"):
        filename = f"{filename}.csv"

    # Persist CSV locally inside the backend-managed reports directory to avoid touching frontend/public.
    reports_dir = REPORT_STORAGE_DIR
    destination_path = reports_dir / filename
    if not payload.get('filename') and entity_set_label and destination_path.exists():
        filename = f"{safe_resource_slug}-{timestamp}.csv"
        destination_path = reports_dir / filename
    try:
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        destination_path.write_bytes(csv_bytes)
    except Exception as exc:
        return jsonify({
            "error": f"Failed to store SAP dataset locally: {exc}"
        }), 500

    report_bucket = "local"
    s3_key = f"reports/{filename}"

    replace_existing_association = _parse_bool_field(
        payload.get('replace_existing'),
        default=not create_new_agent
    )
    if replace_existing_association:
        # Clear any existing report associations for this agent so we mirror Agent Builder behavior.
        AgentReport.query.filter_by(agent_id=agent.id).delete(synchronize_session=False)
        db.session.commit()

    row_count = len(entries)
    processing_summary["row_count"] = row_count
    processing_summary["column_count"] = len(column_names)
    processing_summary["status"] = f"Organized {row_count} rows across {len(column_names)} columns"
    sap_context = {
        "service_id": service_id or metadata.get('service_id'),
        "service_title": metadata.get('service_title') or (service_id if service_id else None),
        "service_role": metadata.get('service_role'),
        "service_url": service_url or metadata.get('service_url'),
        "entity_set_id": entity_set_id or metadata.get('entity_set_id'),
        "entity_set_label": entity_set_label or metadata.get('entity_set_label'),
        "entity_set_description": metadata.get('entity_set_description') or entity_set_label or metadata.get('entity_set_label'),
    }

    columns_info = {
        "columns": column_names,
        "dtypes": {col: "object" for col in column_names},
    }
    sap_context_compact = {k: v for k, v in sap_context.items() if v not in (None, "", [])}
    if sap_context_compact:
        columns_info["sap_context"] = sap_context_compact

    service_identifier = (
        sap_context_compact.get("service_id")
        or metadata.get('service_id')
        or service_id
        or safe_resource_slug
    )
    service_display_name = (
        metadata.get('service_title')
        or service_identifier
        or "SAP Service"
    )
    if isinstance(service_display_name, str):
        service_display_name = service_display_name.strip() or "SAP Service"
    else:
        service_display_name = str(service_display_name)
    service_category_label = f"SAP - {service_display_name}"

    vector_collection_name = payload.get('vector_collection_name') or f"agent_{agent.id}_sap_{safe_resource_slug}"
    vector_collection_name = vector_collection_name[:250]

    report = Report(
        title=report_title,
        original_filename=filename,
        s3_key=s3_key,
        s3_bucket=report_bucket,
        description=payload.get('report_description') or f"SAP OData feed sourced from {resource_path}",
        icon="Database",
        row_count=row_count,
        column_count=len(column_names),
        columns=columns_info,
        vector_collection_name=vector_collection_name,
        file_size_bytes=len(csv_bytes),
        file_hash=file_hash
    )
    report_commit_start = time.perf_counter()
    db.session.add(report)
    db.session.commit()
    db.session.refresh(report)
    processing_summary["report_commit_ms"] = round((time.perf_counter() - report_commit_start) * 1000, 2)
    print(f"[sap-odata] Created report id={report.id} s3_key={s3_key}")

    from pgvector_store import get_db_connection, store_documents  # pylint: disable=import-outside-toplevel

    # Persist SAP lineage metadata for grouping.
    try:
        lineage = ReportLineage.query.filter_by(report_id=report.id).first()
        if lineage is None:
            lineage = ReportLineage(report_id=report.id, report_uuid=report.uuid)
        lineage.service_id = sap_context.get('service_id')
        lineage.service_title = sap_context.get('service_title') or report.title
        lineage.service_role = sap_context.get('service_role')
        lineage.service_url = sap_context.get('service_url')
        lineage.entity_set_id = sap_context.get('entity_set_id')
        lineage.entity_set_label = sap_context.get('entity_set_label')
        lineage.entity_set_description = sap_context.get('entity_set_description') or report.description
        db.session.add(lineage)
        db.session.commit()
    except Exception as exc:  # pragma: no cover - defensive logging
        print(f"[sap-odata] Failed to persist report lineage: {exc}")
        traceback.print_exc()

    documents = ingest_tabular_as_documents_from_bytes(csv_bytes, group_size=chunk_size)
    doc_payload: List[Dict[str, Any]] = []
    base_metadata = {
        "source": "sap_odata",
        "resource_path": resource_path,
        "report_id": report.id,
    }
    if entity_set_id:
        base_metadata["entity_set_id"] = entity_set_id
    if entity_set_label:
        base_metadata["entity_set_label"] = entity_set_label
    if service_id:
        base_metadata["service_id"] = service_id
    if service_url:
        base_metadata["service_url"] = service_url
    for doc in documents:
        doc_payload.append({
            "text": doc.text,
            "metadata": {**base_metadata, **(doc.metadata or {})}
        })

    vector_store_error: Optional[str] = None
    stored_count: Optional[int] = None
    processing_summary["document_chunks"] = len(doc_payload)
    if doc_payload:
        vector_start = time.perf_counter()
        conn = None
        try:
            conn = get_db_connection()
            stored_count = store_documents(conn, doc_payload, vector_collection_name, doc_type='chunk')
        except Exception as exc:  # pragma: no cover - defensive logging
            vector_store_error = str(exc)
            print(f"[sap-odata] vector store error: {exc}")
            traceback.print_exc()
            stored_count = None
        finally:
            if conn:
                conn.close()
        processing_summary["vector_store_ms"] = round((time.perf_counter() - vector_start) * 1000, 2)
    else:
        processing_summary["vector_store_ms"] = 0.0

    s3_info = {
        "bucket": report_bucket,
        "key": s3_key,
        "size_bytes": len(csv_bytes),
        "local_path": str(destination_path)
    }

    processing_summary["total_ms"] = round((time.perf_counter() - overall_start) * 1000, 2)

    # Ensure agent-report association
    association = AgentReport.query.filter_by(agent_id=agent.id, report_id=report.id).first()
    if not association:
        association = AgentReport(
            agent_id=agent.id,
            report_id=report.id,
            display_order=payload.get('display_order') or 0
        )
        db.session.add(association)
        db.session.commit()

    # Optionally auto-generate CAQs and dashboard tiles similar to Agent Builder flow.
    auto_caq = _parse_bool_field(payload.get('auto_caq'), default=True)
    auto_dashboard = _parse_bool_field(payload.get('auto_dashboard'), default=True)
    requested_tile_target = _parse_int_field(
        payload.get('dashboard_tile_count'),
        default=SAP_SERVICE_TILE_TARGET,
        minimum=0,
        maximum=AUTO_TILE_MAX_COUNT,
    )

    if auto_caq and SAP_SERVICE_CAQ_TARGET > 0:
        try:
            existing_caq_count = (
                db.session.query(func.count(CAQ.id))
                .filter(CAQ.agent_id == agent.id, CAQ.category == service_category_label)
                .scalar()
            ) or 0
            missing_caqs = SAP_SERVICE_CAQ_TARGET - existing_caq_count
            if missing_caqs > 0:
                caqs = generate_auto_caqs(
                    csv_bytes,
                    agent.id,
                    category=service_category_label,
                    report_id=report.id,
                    report_title=service_display_name,
                    max_questions=SAP_SERVICE_CAQ_TARGET,
                )
                created = 0
                for idx, caq in enumerate(caqs[:missing_caqs]):
                    caq.order_index = existing_caq_count + idx
                    db.session.add(caq)
                    created += 1
                if created:
                    db.session.commit()
                    print(
                        f"[sap-odata] Generated {created} auto CAQs for agent {agent.id} (service {service_display_name})"
                    )
        except Exception as exc:
            print(f"[sap-odata] Auto-CAQ generation failed: {exc}")
            traceback.print_exc()

    if auto_dashboard and requested_tile_target > 0:
        try:
            existing_tiles_count = (
                db.session.query(func.count(DashboardTileV2.id))
                .filter_by(agent_id=agent.id, tab_name=service_display_name)
                .scalar()
            ) or 0
            missing_tiles = requested_tile_target - existing_tiles_count
            if missing_tiles > 0:
                service_tab_number = (
                    db.session.query(DashboardTileV2.tab_number)
                    .filter_by(agent_id=agent.id, tab_name=service_display_name)
                    .order_by(DashboardTileV2.tab_number.asc())
                    .limit(1)
                    .scalar()
                )
                if service_tab_number is None:
                    max_tab_number = (
                        db.session.query(func.max(DashboardTileV2.tab_number))
                        .filter_by(agent_id=agent.id)
                        .scalar()
                    )
                    service_tab_number = (max_tab_number + 1) if max_tab_number is not None else 0

                tiles = generate_auto_tiles(
                    csv_bytes,
                    agent.id,
                    tab_number=service_tab_number,
                    tab_name=service_display_name,
                    max_tiles=requested_tile_target,
                    user_prompt=payload.get("system_prompt") or payload.get("user_prompt"),
                )
                created_tiles = 0
                for idx, tile in enumerate(tiles[:missing_tiles]):
                    tile.order_index = existing_tiles_count + idx
                    db.session.add(tile)
                    created_tiles += 1
                if created_tiles:
                    db.session.commit()
                    print(
                        f"[sap-odata] Generated {created_tiles} auto dashboard tiles for agent {agent.id} "
                        f"(service {service_display_name}, target={requested_tile_target})"
                    )
        except Exception as exc:
            print(f"[sap-odata] Auto-Tiles generation failed: {exc}")
            traceback.print_exc()

    assigned_access_tags: Optional[List[str]] = None
    incoming_access_tags = (
        payload.get('access_tags')
        or payload.get('access_roles')
        or payload.get('allowed_roles')
    )
    default_access_tags: List[str] = []
    if create_new_agent and _builder_user:
        builder_tags = [
            (tag or "").strip().lower()
            for tag in (_builder_user.access_tags or [])
            if (tag or "").strip()
        ]
        if _builder_user.has_builder_privileges() and AGENT_BUILDER_ACCESS_TAG not in builder_tags:
            builder_tags.append(AGENT_BUILDER_ACCESS_TAG)
        default_access_tags = sorted({tag for tag in builder_tags if tag})

    if isinstance(incoming_access_tags, list):
        assigned_access_tags = _replace_agent_role_assignments(agent.id, incoming_access_tags, auto_commit=True)
    else:
        if default_access_tags:
            assigned_access_tags = _replace_agent_role_assignments(agent.id, default_access_tags, auto_commit=True)
        else:
            access_map = _get_agent_access_map()
            assigned_access_tags = sorted(access_map.get(agent.id, []))

    response_payload: Dict[str, Any] = {
        "success": True,
        "agent": {
            "id": agent.id,
            "name": agent.name,
            "label": agent.label
        },
        "report": {
            "id": report.id,
            "title": report.title,
            "row_count": report.row_count,
            "column_count": report.column_count,
            "vector_collection_name": report.vector_collection_name,
            "s3_key": report.s3_key,
            "original_filename": report.original_filename,
            "entity_set_id": entity_set_id or None,
            "entity_set_label": entity_set_label or None,
            "reused_existing_report": False,
            "sap_context": sap_context_compact or None,
        },
        "sap": {
            "resource_path": resource_path,
            "total_rows": len(entries),
            "entity_set_id": entity_set_id or None,
            "entity_set_label": entity_set_label or None,
            "service_id": service_id or None,
            "service_url": service_url or None,
            "metadata": metadata or None,
        },
    }

    if s3_info:
        response_payload["s3"] = s3_info
    if stored_count is not None:
        response_payload["vector_store"] = {
            "collection_name": vector_collection_name,
            "stored_documents": stored_count
        }
        processing_summary["stored_documents"] = stored_count
    if vector_store_error:
        response_payload["vector_store_error"] = vector_store_error
    response_payload["processing_summary"] = processing_summary
    if assigned_access_tags is not None:
        response_payload["agent"]["access_tags"] = assigned_access_tags

    return jsonify(response_payload), 201


# ===== DEBUG CONFIGURATION =====
if __name__ == '__main__':
    import os
    
    # Enable remote debugging if DEBUG_MODE environment variable is set
    if os.getenv('DEBUG_MODE') == 'attach':
        try:
            import debugpy
            debugpy.listen(('localhost', 5678))
            print("?? Debugger listening on localhost:5678")
            print("?? Use 'Flask Debug (Attach)' configuration in VS Code")
            # Don't wait for client - let the app start and attach when ready
        except ImportError:
            print("?? debugpy not installed. Install with: pip install debugpy")
    
    port = int(os.getenv("PORT") or os.getenv("BACKEND_PORT") or 5001)
    print(f"Starting backend on port {port} (set PORT or BACKEND_PORT to override)")

    # Run Flask app in debug mode compatible with VS Code debugger
    app.run(
        debug=False,
        host='0.0.0.0',
        port=port,
        use_reloader=False,  # Disable auto-reloader (conflicts with VS Code debugger)
        use_debugger=False   # VS Code handles debugging itself
    )
