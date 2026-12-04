from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.repositories import cases as repo
from app.routers.deps import get_ctx, require
from app.schemas.cases import (CaseCreate, CaseDetail, CaseEventOut, CaseNoteCreate, CaseNoteOut, CasePatch,
                               CaseSummary, EvidenceCreate, EvidenceOut)
from app.schemas.common import Page
from app.services import case_service
from app.services.context import Principal, RequestContext

router = APIRouter(prefix="/cases", tags=["cases"])


@router.post("", response_model=CaseDetail, status_code=201)
def create_case(body: CaseCreate, db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
                principal: Principal = Depends(require("case:create"))):
    case = case_service.create(db, ctx, principal, **body.model_dump())
    db.commit()
    return case_service.detail_view(db, case)


@router.get("", response_model=Page[CaseSummary])
def list_cases(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), status: str | None = None,
               priority: str | None = None, jurisdiction: str | None = None,
               lead_investigator_id: str | None = None, q: str | None = None, db: Session = Depends(get_db),
               principal: Principal = Depends(require("case:read"))):
    rows, total = repo.list_cases(db, limit, offset, scopes=principal.scopes, status=status, priority=priority,
                                  jurisdiction=jurisdiction, lead_investigator_id=lead_investigator_id, q=q)
    return {"items": rows, "total": total, "limit": limit, "offset": offset}


@router.get("/{case_id}", response_model=CaseDetail)
def get_case(case_id: str, db: Session = Depends(get_db), principal: Principal = Depends(require("case:read"))):
    return case_service.detail_view(db, case_service.get_or_404(db, principal, case_id))


@router.patch("/{case_id}", response_model=CaseDetail)
def patch_case(case_id: str, body: CasePatch, db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
               principal: Principal = Depends(require("case:update"))):
    data = body.model_dump(exclude_unset=True)
    kwargs = {k: v for k, v in data.items() if k in ("title", "summary", "status", "priority",
                                                     "lead_investigator_id", "link_analysis_ids",
                                                     "link_match_ids", "version")}
    case = case_service.update(db, ctx, principal, case_id, **kwargs)
    db.commit()
    return case_service.detail_view(db, case)


@router.post("/{case_id}/notes", response_model=CaseNoteOut, status_code=201)
def add_note(case_id: str, body: CaseNoteCreate, db: Session = Depends(get_db),
             ctx: RequestContext = Depends(get_ctx), principal: Principal = Depends(require("case:note"))):
    note = case_service.add_note(db, ctx, principal, case_id, body.body)
    db.commit()
    return note


@router.post("/{case_id}/evidence", response_model=EvidenceOut, status_code=201)
def add_evidence(case_id: str, body: EvidenceCreate, db: Session = Depends(get_db),
                 ctx: RequestContext = Depends(get_ctx), principal: Principal = Depends(require("case:evidence"))):
    ev = case_service.add_evidence(db, ctx, principal, case_id, **body.model_dump())
    db.commit()
    return ev


@router.get("/{case_id}/events", response_model=Page[CaseEventOut])
def case_events(case_id: str, limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0),
                db: Session = Depends(get_db), principal: Principal = Depends(require("case:read"))):
    case = case_service.get_or_404(db, principal, case_id)
    rows, total = repo.events(db, case.id, limit, offset)
    return {"items": rows, "total": total, "limit": limit, "offset": offset}
