from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.database.session import get_db
from app.repositories import matches as repo
from app.routers.deps import require
from app.schemas.common import Page
from app.schemas.matches import MatchOut
from app.services.context import Principal
from app.services.screening_service import match_view

router = APIRouter(prefix="/matches", tags=["matches"])


@router.get("", response_model=Page[MatchOut])
def list_matches(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                 review_status: str | None = None, analysis_id: str | None = None, priority: str | None = None,
                 db: Session = Depends(get_db), principal: Principal = Depends(require("match:read"))):
    rows, total = repo.list_matches(db, limit, offset, scopes=principal.scopes, review_status=review_status,
                                    analysis_id=analysis_id, priority=priority)
    return {"items": [match_view(r) for r in rows], "total": total, "limit": limit, "offset": offset}


@router.get("/{match_id}", response_model=MatchOut)
def get_match(match_id: str, db: Session = Depends(get_db), principal: Principal = Depends(require("match:read"))):
    row = repo.get_with_context(db, match_id, principal.scopes)
    if not row:
        raise NotFoundError("Match not found")
    return match_view(row)
