from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuditEvent
from app.repositories.base import paginate


def list_events(db: Session, limit: int, offset: int, *, actor_id=None, action=None, category=None,
                target_type=None, target_id=None, case_id=None, status=None, request_id=None,
                created_from=None, created_to=None):
    stmt = select(AuditEvent).order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
    for col, val in ((AuditEvent.actor_id, actor_id), (AuditEvent.action, action), (AuditEvent.category, category),
                     (AuditEvent.target_type, target_type), (AuditEvent.target_id, target_id),
                     (AuditEvent.case_id, case_id), (AuditEvent.status, status),
                     (AuditEvent.request_id, request_id)):
        if val:
            stmt = stmt.where(col == val)
    if created_from:
        stmt = stmt.where(AuditEvent.created_at >= created_from)
    if created_to:
        stmt = stmt.where(AuditEvent.created_at <= created_to)
    return paginate(db, stmt, limit, offset)


def count_failures(db: Session, action: str, target_id: str, since_iso: str) -> int:
    return db.scalar(select(func.count()).select_from(AuditEvent).where(
        AuditEvent.action == action, AuditEvent.target_id == target_id, AuditEvent.status == "failure",
        AuditEvent.created_at >= since_iso)) or 0
