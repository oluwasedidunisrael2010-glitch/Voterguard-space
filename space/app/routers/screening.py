from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.routers.deps import get_ctx, require
from app.schemas.matches import ScreeningRequest, ScreeningResult
from app.services import screening_service
from app.services.context import Principal, RequestContext

router = APIRouter(prefix="/screening", tags=["screening"])


@router.post("", response_model=ScreeningResult)
def run_screening(body: ScreeningRequest, db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
                  principal: Principal = Depends(require("screening:run"))):
    result = screening_service.run(db, ctx, principal, analysis_id=body.analysis_id,
                                   jurisdiction_codes=body.jurisdiction_codes,
                                   max_distance=body.max_hamming_distance, limit=body.limit)
    db.commit()
    return result
