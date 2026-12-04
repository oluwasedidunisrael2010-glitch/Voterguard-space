from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.routers.deps import get_ctx, require
from app.schemas.common import Page
from app.schemas.security import AcknowledgementCreate, AcknowledgementOut, SecurityEventOut
from app.services import security_service
from app.services.context import Principal, RequestContext

router = APIRouter(prefix="/security", tags=["security"])


@router.get("/events", response_model=Page[SecurityEventOut])
def list_events(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), severity: str | None = None,
                event_type: str | None = None, acknowledged: bool | None = None, db: Session = Depends(get_db),
                _: Principal = Depends(require("security:read"))):
    items, total = security_service.list_events(db, limit, offset, severity=severity, event_type=event_type,
                                                acknowledged=acknowledged)
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.post("/events/{event_id}/acknowledgements", response_model=AcknowledgementOut, status_code=201)
def acknowledge(event_id: str, body: AcknowledgementCreate | None = None, db: Session = Depends(get_db),
                ctx: RequestContext = Depends(get_ctx),
                principal: Principal = Depends(require("security:acknowledge"))):
    ack = security_service.acknowledge(db, ctx, principal, event_id, body.notes if body else "")
    db.commit()
    return ack
