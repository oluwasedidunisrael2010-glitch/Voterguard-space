from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SecurityEvent, SecurityEventAcknowledgement
from app.repositories.base import paginate


def get(db: Session, event_id: str) -> SecurityEvent | None:
    return db.get(SecurityEvent, event_id)


def acknowledgements(db: Session, event_ids: list[str]):
    if not event_ids:
        return []
    return db.scalars(select(SecurityEventAcknowledgement)
                      .where(SecurityEventAcknowledgement.security_event_id.in_(event_ids))
                      .order_by(SecurityEventAcknowledgement.acknowledged_at)).all()


def list_events(db: Session, limit: int, offset: int, *, severity=None, event_type=None, acknowledged=None):
    stmt = select(SecurityEvent).order_by(SecurityEvent.created_at.desc(), SecurityEvent.id.desc())
    if severity:
        stmt = stmt.where(SecurityEvent.severity == severity)
    if event_type:
        stmt = stmt.where(SecurityEvent.event_type == event_type)
    acked = select(SecurityEventAcknowledgement.security_event_id)
    if acknowledged is True:
        stmt = stmt.where(SecurityEvent.id.in_(acked))
    elif acknowledged is False:
        stmt = stmt.where(SecurityEvent.id.not_in(acked))
    return paginate(db, stmt, limit, offset)
