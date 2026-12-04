"""Initial VoterGuard schema, applied verbatim from alembic/sql/0001_initial.sql.

Revision ID: 0001
Revises:
"""
import re
from pathlib import Path

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

SQL_FILE = Path(__file__).resolve().parent.parent / "sql" / "0001_initial.sql"

TABLES_REVERSE = [
    "settings", "sync_operation_receipts", "sync_devices", "security_event_acknowledgements", "security_events",
    "audit_events", "case_events", "case_evidence", "case_notes", "case_matches", "case_analyses", "cases",
    "reviews", "matches", "reference_images", "ai_assessments", "analysis_findings", "analysis_checks", "analyses",
    "assets", "auth_sessions", "user_roles", "users", "role_permissions", "permissions", "roles",
]


def _statements() -> list[str]:
    lines = [ln for ln in SQL_FILE.read_text().splitlines() if not ln.strip().startswith("--")]
    text = "\n".join(lines)
    stmts = [s.strip() for s in text.split(";") if s.strip()]
    # PRAGMAs cannot run inside a transaction; they are applied per-connection by the app/engine instead.
    return [s for s in stmts if not s.upper().startswith("PRAGMA")]


def upgrade() -> None:
    bind = op.get_bind()
    for stmt in _statements():
        bind.execute(sa.text(stmt))


def downgrade() -> None:
    bind = op.get_bind()
    for table in TABLES_REVERSE:
        bind.execute(sa.text(f"DROP TABLE IF EXISTS {table}"))
