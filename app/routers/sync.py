from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.routers.deps import get_ctx, require
from app.schemas.sync import (SyncBatchRequest, SyncBatchResponse, SyncChangesResponse, SyncOperationResult,
                              SyncResolveRequest, SyncStatus)
from app.core.utils import now_iso
from app.services import sync_service
from app.services.context import Principal, RequestContext

router = APIRouter(prefix="/sync", tags=["sync"])


@router.post("/batch", response_model=SyncBatchResponse)
def batch(body: SyncBatchRequest, db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
          principal: Principal = Depends(require("sync:use"))):
    results = sync_service.process_batch(db, ctx, principal, body.client_id, body.device_label,
                                         [o.model_dump() for o in body.operations])
    return {"client_id": body.client_id, "results": results, "server_time": now_iso()}


@router.get("/changes", response_model=SyncChangesResponse)
def changes(cursor: str | None = None, limit: int = Query(100, ge=1, le=500), client_id: str | None = Query(None),
            db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
            principal: Principal = Depends(require("sync:use"))):
    result = sync_service.changes(db, principal, client_id or ctx.client_id, cursor, limit)
    db.commit()
    return result


@router.get("/status", response_model=SyncStatus)
def sync_status(client_id: str | None = Query(None), db: Session = Depends(get_db),
                ctx: RequestContext = Depends(get_ctx), principal: Principal = Depends(require("sync:use"))):
    return sync_service.status(db, principal, client_id or ctx.client_id)


@router.post("/resolve", response_model=SyncOperationResult)
def resolve(body: SyncResolveRequest, db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
            principal: Principal = Depends(require("sync:use"))):
    result = sync_service.resolve(db, ctx, principal, body.client_id, body.idempotency_key, body.resolution)
    db.commit()
    return result
