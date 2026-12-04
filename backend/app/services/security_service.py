from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError
from app.core.utils import new_id, now_iso
from app.models import SecurityEvent, SecurityEventAcknowledgement
from app.repositories import security as repo
from app.services import audit_service
from app.services.context import Principal, RequestContext


def record(db: Session, event_type: str, severity: str, source: str, message: str, *,
           actor_id: str | None = None) -> SecurityEvent:
    ev = SecurityEvent(id=new_id(), actor_id=actor_id, event_type=event_type, severity=severity, source=source,
                       message_redacted=audit_service.redact(message), created_at=now_iso())
    db.add(ev)
    db.flush()
    return ev


def list_events(db: Session, limit: int, offset: int, **filters):
    rows, total = repo.list_events(db, limit, offset, **filters)
    acks = repo.acknowledgements(db, [r.id for r in rows])
    by_event: dict[str, list] = {}
    for a in acks:
        by_event.setdefault(a.security_event_id, []).append(a)
    items = []
    for r in rows:
        items.append({"id": r.id, "actor_id": r.actor_id, "event_type": r.event_type, "severity": r.severity,
                      "source": r.source, "message_redacted": r.message_redacted, "created_at": r.created_at,
                      "acknowledged": r.id in by_event, "acknowledgements": by_event.get(r.id, [])})
    return items, total


def acknowledge(db: Session, ctx: RequestContext, principal: Principal, event_id: str,
                notes: str) -> SecurityEventAcknowledgement:
    ev = repo.get(db, event_id)
    if not ev:
        raise NotFoundError("Security event not found")
    if any(a.acknowledged_by == principal.id for a in repo.acknowledgements(db, [event_id])):
        raise ConflictError("Event already acknowledged by this user")
    ack = SecurityEventAcknowledgement(id=new_id(), security_event_id=event_id, acknowledged_by=principal.id,
                                       notes=notes.strip(), acknowledged_at=now_iso())
    db.add(ack)
    audit_service.record(db, ctx, principal, "security", "security_event.acknowledge",
                         target_type="security_event", target_id=event_id)
    db.flush()
    return ack
