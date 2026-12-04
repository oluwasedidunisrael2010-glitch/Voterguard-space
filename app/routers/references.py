from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.repositories import references as repo
from app.routers.deps import get_ctx, require
from app.schemas.common import Page
from app.schemas.references import ReferenceCreate, ReferenceOut, ReferencePatch
from app.services import reference_service
from app.services.context import Principal, RequestContext

router = APIRouter(prefix="/references", tags=["references"])


@router.post("", response_model=ReferenceOut, status_code=201)
def create(body: ReferenceCreate, db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
           principal: Principal = Depends(require("reference:create"))):
    ref = reference_service.create(db, ctx, principal, asset_id=body.asset_id, label=body.label,
                                   jurisdiction_code=body.jurisdiction_code, notes=body.notes)
    db.commit()
    return reference_service.view(db, ref)


@router.get("", response_model=Page[ReferenceOut])
def list_references(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                    jurisdiction_code: str | None = None, status: str | None = None, q: str | None = None,
                    include_archived: bool = False, db: Session = Depends(get_db),
                    principal: Principal = Depends(require("reference:read"))):
    rows, total = repo.list_references(db, limit, offset, scopes=principal.scopes,
                                       jurisdiction_code=jurisdiction_code, status=status, q=q,
                                       include_archived=include_archived)
    return {"items": [reference_service.view(db, r) for r in rows], "total": total, "limit": limit, "offset": offset}


@router.get("/{ref_id}", response_model=ReferenceOut)
def get_reference(ref_id: str, db: Session = Depends(get_db),
                  principal: Principal = Depends(require("reference:read"))):
    return reference_service.view(db, reference_service.get_or_404(db, principal, ref_id))


@router.patch("/{ref_id}", response_model=ReferenceOut)
def patch_reference(ref_id: str, body: ReferencePatch, db: Session = Depends(get_db),
                    ctx: RequestContext = Depends(get_ctx),
                    principal: Principal = Depends(require("reference:update"))):
    ref = reference_service.update(db, ctx, principal, ref_id, **body.model_dump())
    db.commit()
    return reference_service.view(db, ref)


@router.delete("/{ref_id}", response_model=ReferenceOut)
def delete_reference(ref_id: str, db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
                     principal: Principal = Depends(require("reference:delete"))):
    ref = reference_service.archive(db, ctx, principal, ref_id)
    db.commit()
    return reference_service.view(db, ref)
