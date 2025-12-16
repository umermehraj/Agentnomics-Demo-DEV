"""
Restore missing report metadata and agent-report links from an extracted SQL dump.

Steps performed:
1. Parse COPY sections for `reports` and `agent_reports` from the generated
   `backups/agent_reports_restore_data.sql`.
2. Insert any report rows that are missing from the current database.
3. Insert any agent-report junction rows that reference existing agents/reports.
4. Reset the reports sequence so future inserts continue correctly.

Run this script after generating `backups/agent_reports_restore_data.sql`, e.g.:
    pg_restore -a -t reports -t agent_reports \
        -f backups/agent_reports_restore_data.sql scripts/db/agentnomics-20251101-003628.dump
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
import sys
from typing import Iterable, List

from sqlalchemy import text as sa_text

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.append(str(BACKEND_DIR))

from server import app  # type: ignore  # reuses existing Flask app / db config
from models import db  # type: ignore
from models_phase1 import Agent, AgentReport, Report  # type: ignore


DATA_SQL_PATH = Path("backups/agent_reports_restore_data.sql")


def parse_copy_rows(sql: str, table: str) -> List[List[str | None]]:
    """Extract rows from the COPY block for a given table."""
    marker = f"COPY public.{table}"
    try:
        start = sql.index(marker)
    except ValueError as exc:  # pragma: no cover - defensive guard
        raise RuntimeError(f"Could not find COPY block for table '{table}'") from exc

    start = sql.index("\n", start) + 1  # move to the first data line
    try:
        end = sql.index("\\.\n", start)
    except ValueError as exc:  # pragma: no cover - defensive guard
        raise RuntimeError(f"Malformed COPY block for table '{table}'") from exc

    lines = [
        line
        for line in sql[start:end].splitlines()
        if line.strip()
    ]

    parsed: List[List[str | None]] = []
    for line in lines:
        parts = [None if value == r"\N" else value for value in line.split("\t")]
        parsed.append(parts)
    return parsed


def load_reports(rows: Iterable[List[str | None]]) -> int:
    """Insert missing report rows from COPY data."""
    existing_ids = {
        report_id for (report_id,) in db.session.query(Report.id).all()
    }
    inserted = 0

    for row in rows:
        report_id = int(row[0])  # type: ignore[arg-type]
        if report_id in existing_ids:
            continue

        report = Report(
            id=report_id,
            uuid=uuid.UUID(row[1]) if row[1] else uuid.uuid4(),
            title=row[2],
            original_filename=row[3],
            s3_key=row[4],
            s3_bucket=row[5],
            s3_region=row[6],
            db_table_name=row[7],
            db_schema=row[8],
            description=row[9],
            icon=row[10] or "FileSpreadsheet",
            row_count=int(row[11]) if row[11] else None,
            column_count=int(row[12]) if row[12] else None,
            columns=json.loads(row[13]) if row[13] else None,
            vector_collection_name=row[14],
            file_size_bytes=int(row[15]) if row[15] else None,
            file_hash=row[16],
            created_at=datetime.fromisoformat(row[17]) if row[17] else None,
            updated_at=datetime.fromisoformat(row[18]) if row[18] else None,
        )
        db.session.add(report)
        inserted += 1

    if inserted:
        db.session.commit()
        # Ensure future inserts continue at the max id.
        db.session.execute(
            sa_text("SELECT setval('reports_id_seq', (SELECT MAX(id) FROM reports));")
        )
        db.session.commit()
    return inserted


def load_agent_reports(rows: Iterable[List[str | None]]) -> int:
    """Insert missing agent-report links when their references exist."""
    valid_agent_ids = {
        agent_id for (agent_id,) in db.session.query(Agent.id).all()
    }
    valid_report_ids = {
        report_id for (report_id,) in db.session.query(Report.id).all()
    }
    existing_pairs = {
        (agent_id, report_id)
        for agent_id, report_id in db.session.query(
            AgentReport.agent_id, AgentReport.report_id
        ).all()
    }

    inserted = 0
    for row in rows:
        agent_id = int(row[0])  # type: ignore[arg-type]
        report_id = int(row[1])  # type: ignore[arg-type]
        display_order = int(row[2]) if row[2] else 0
        created_at = datetime.fromisoformat(row[3]) if row[3] else None

        if agent_id not in valid_agent_ids:
            continue
        if report_id not in valid_report_ids:
            continue
        if (agent_id, report_id) in existing_pairs:
            continue

        agent_report = AgentReport(
            agent_id=agent_id,
            report_id=report_id,
            display_order=display_order,
            created_at=created_at,
        )
        db.session.add(agent_report)
        inserted += 1

    if inserted:
        db.session.commit()
    return inserted


def main() -> None:
    if not DATA_SQL_PATH.exists():
        raise SystemExit(
            f"Expected data SQL file at {DATA_SQL_PATH}. "
            "Run pg_restore to generate it before executing this script."
        )

    sql_text = DATA_SQL_PATH.read_text(encoding="utf-8")

    agent_report_rows = parse_copy_rows(sql_text, "agent_reports")
    report_rows = parse_copy_rows(sql_text, "reports")

    with app.app_context():
        reports_added = load_reports(report_rows)
        if reports_added:
            print(f"Inserted {reports_added} missing reports.")
        else:
            print("No new reports were inserted.")

        links_added = load_agent_reports(agent_report_rows)
        if links_added:
            print(f"Inserted {links_added} missing agent-report links.")
        else:
            print("No new agent-report links were inserted.")


if __name__ == "__main__":
    main()
