from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.routers.deps import require
from app.schemas.audit import AuditEventOut
from app.schemas.common import Page
from app.services import audit_service
from app.services.context import Principal

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/events", response_model=Page[AuditEventOut])
def list_events(limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0), actor_id: str | None = None,
                action: str | None = None, category: str | None = None, target_type: str | None = None,
                target_id: str | None = None, case_id: str | None = None, status: str | None = None,
                request_id: str | None = None, created_from: str | None = None, created_to: str | None = None,
                db: Session = Depends(get_db), _: Principal = Depends(require("audit:read"))):
    rows, total = audit_service.list_events(db, limit, offset, actor_id=actor_id, action=action, category=category,
                                            target_type=target_type, target_id=target_id, case_id=case_id,
                                            status=status, request_id=request_id, created_from=created_from,
                                            created_to=created_to)
    return {"items": rows, "total": total, "limit": limit, "offset": offset}
