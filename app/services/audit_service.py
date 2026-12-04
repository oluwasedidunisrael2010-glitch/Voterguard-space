import re

from sqlalchemy.orm import Session

from app.core.utils import new_id, now_iso
from app.models import AuditEvent
from app.repositories import audit as repo
from app.services.context import Principal, RequestContext

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_TOKEN = re.compile(r"\b[A-Za-z0-9_\-]{32,}\b")


def redact(text: str, limit: int = 500) -> str:
    text = _EMAIL.sub("[email]", text or "")
    text = _TOKEN.sub("[token]", text)
    return text[:limit]


def record(db: Session, ctx: RequestContext | None, principal: Principal | None, category: str, action: str, *,
           target_type: str | None = None, target_id: str | None = None, status: str = "success",
           detail: str = "", case_id: str | None = None, actor_id: str | None = None) -> AuditEvent:
    ev = AuditEvent(
        id=new_id(), request_id=ctx.request_id if ctx else None,
        actor_id=principal.id if principal else actor_id,
        actor_role_snapshot=",".join(principal.roles) if principal else None,
        category=category, action=action, target_type=target_type, target_id=target_id, case_id=case_id,
        status=status, detail_redacted=redact(detail), client_id=ctx.client_id if ctx else None,
        created_at=now_iso())
    db.add(ev)
    db.flush()
    return ev


def list_events(db: Session, limit: int, offset: int, **filters):
    return repo.list_events(db, limit, offset, **filters)
