from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.constants import OPEN_REVIEW_STATUSES
from app.database.session import get_db
from app.repositories import matches as match_repo
from app.routers.deps import get_ctx, require
from app.schemas.common import Page
from app.schemas.matches import MatchOut
from app.schemas.reviews import EscalationCreate, ReviewCreate, ReviewOut, ReviewResult
from app.services import review_service
from app.services.context import Principal, RequestContext
from app.services.screening_service import match_view

router = APIRouter(tags=["reviews"])


@router.get("/reviews/queue", response_model=Page[MatchOut])
def queue(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), include_escalated: bool = False,
          db: Session = Depends(get_db), principal: Principal = Depends(require("review:read"))):
    statuses = OPEN_REVIEW_STATUSES + (("Escalated",) if include_escalated else ())
    rows, total = match_repo.list_matches(db, limit, offset, scopes=principal.scopes, statuses=statuses,
                                          queue_order=True)
    return {"items": [match_view(r) for r in rows], "total": total, "limit": limit, "offset": offset}


@router.post("/matches/{match_id}/reviews", response_model=ReviewResult, status_code=201)
def create_review(match_id: str, body: ReviewCreate, db: Session = Depends(get_db),
                  ctx: RequestContext = Depends(get_ctx), principal: Principal = Depends(require("review:create"))):
    result = review_service.create_review(db, ctx, principal, match_id, body.decision, body.notes,
                                          body.match_version)
    db.commit()
    return result


@router.get("/matches/{match_id}/reviews", response_model=list[ReviewOut])
def list_reviews(match_id: str, db: Session = Depends(get_db),
                 principal: Principal = Depends(require("review:read"))):
    return review_service.history(db, principal, match_id)


@router.post("/matches/{match_id}/overrides", response_model=ReviewResult, status_code=201)
def override(match_id: str, body: ReviewCreate, db: Session = Depends(get_db),
             ctx: RequestContext = Depends(get_ctx), principal: Principal = Depends(require("review:override"))):
    result = review_service.override(db, ctx, principal, match_id, body.decision, body.notes, body.match_version)
    db.commit()
    return result


@router.post("/matches/{match_id}/escalations", response_model=ReviewResult, status_code=201)
def escalate(match_id: str, body: EscalationCreate, db: Session = Depends(get_db),
             ctx: RequestContext = Depends(get_ctx), principal: Principal = Depends(require("review:escalate"))):
    result = review_service.escalate(db, ctx, principal, match_id, body.notes, body.match_version)
    db.commit()
    return result
