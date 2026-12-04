from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.repositories import analyses as repo
from app.routers.deps import get_ai_adapter, get_ctx, require
from app.schemas.analyses import (AIAssessmentOut, AIAssessmentRequest, AnalysisCreate, AnalysisDetail,
                                  AnalysisPatch, AnalysisSummary)
from app.schemas.common import Page
from app.services import ai_service, analysis_service
from app.services.ai_adapter import AIAdapter
from app.services.context import Principal, RequestContext

router = APIRouter(prefix="/analyses", tags=["analyses"])


@router.post("", response_model=AnalysisDetail, status_code=201)
def create(body: AnalysisCreate, db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
           principal: Principal = Depends(require("analysis:create"))):
    row = analysis_service.create(db, ctx, principal, asset_id=body.asset_id, case_id=body.case_id,
                                  reference_notes=body.reference_notes)
    db.commit()
    return analysis_service.detail_view(db, principal, row)


@router.get("", response_model=Page[AnalysisSummary])
def list_analyses(limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), case_id: str | None = None,
                  quality: str | None = None, include_archived: bool = False, db: Session = Depends(get_db),
                  _: Principal = Depends(require("analysis:read"))):
    rows, total = repo.list_analyses(db, limit, offset, case_id=case_id, quality=quality,
                                     include_archived=include_archived)
    return {"items": [analysis_service.summary_view(a, asset) for a, asset in rows], "total": total,
            "limit": limit, "offset": offset}


@router.get("/{analysis_id}", response_model=AnalysisDetail)
def get_analysis(analysis_id: str, db: Session = Depends(get_db),
                 principal: Principal = Depends(require("analysis:read"))):
    return analysis_service.detail_view(db, principal, analysis_service.get_or_404(db, analysis_id))


@router.patch("/{analysis_id}", response_model=AnalysisDetail)
def patch_analysis(analysis_id: str, body: AnalysisPatch, db: Session = Depends(get_db),
                   ctx: RequestContext = Depends(get_ctx),
                   principal: Principal = Depends(require("analysis:update"))):
    fields = body.model_dump(exclude_unset=True)
    kwargs = {k: v for k, v in fields.items() if k in ("reference_notes", "reviewer_notes", "case_id", "archived",
                                                       "version")}
    row = analysis_service.update(db, ctx, principal, analysis_id, **kwargs)
    db.commit()
    return analysis_service.detail_view(db, principal, row)


@router.post("/{analysis_id}/ai-assessments", response_model=AIAssessmentOut, status_code=201)
def create_ai_assessment(analysis_id: str, body: AIAssessmentRequest | None = None,
                         db: Session = Depends(get_db), ctx: RequestContext = Depends(get_ctx),
                         principal: Principal = Depends(require("ai:run")),
                         adapter: AIAdapter = Depends(get_ai_adapter)):
    row = ai_service.assess(db, ctx, principal, adapter, analysis_id, (body.task if body else "technical_advisory"))
    db.commit()
    return analysis_service.assessment_view(row, principal)


@router.get("/{analysis_id}/ai-assessments", response_model=list[AIAssessmentOut])
def list_ai_assessments(analysis_id: str, db: Session = Depends(get_db),
                        principal: Principal = Depends(require("analysis:read"))):
    analysis_service.get_or_404(db, analysis_id)
    return [analysis_service.assessment_view(r, principal) for r in repo.assessments(db, analysis_id)]
