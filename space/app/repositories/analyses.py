from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AIAssessment, Analysis, AnalysisCheck, AnalysisFinding, Asset, AuditEvent
from app.repositories.base import paginate


def get(db: Session, analysis_id: str) -> Analysis | None:
    return db.get(Analysis, analysis_id)


def list_analyses(db: Session, limit: int, offset: int, *, case_id=None, quality=None, include_archived=False,
                  created_by=None):
    stmt = (select(Analysis, Asset).join(Asset, Asset.id == Analysis.asset_id)
            .order_by(Analysis.created_at.desc(), Analysis.id))
    if case_id:
        stmt = stmt.where(Analysis.case_id == case_id)
    if quality:
        stmt = stmt.where(Analysis.quality == quality)
    if created_by:
        stmt = stmt.where(Analysis.created_by == created_by)
    if not include_archived:
        stmt = stmt.where(Analysis.archived_at.is_(None))
    return paginate(db, stmt, limit, offset, scalars=False)


def checks(db: Session, analysis_id: str):
    return db.scalars(select(AnalysisCheck).where(AnalysisCheck.analysis_id == analysis_id)
                      .order_by(AnalysisCheck.created_at, AnalysisCheck.name)).all()


def findings(db: Session, analysis_id: str):
    return db.scalars(select(AnalysisFinding).where(AnalysisFinding.analysis_id == analysis_id)
                      .order_by(AnalysisFinding.created_at, AnalysisFinding.category)).all()


def assessments(db: Session, analysis_id: str):
    return db.scalars(select(AIAssessment).where(AIAssessment.analysis_id == analysis_id)
                      .order_by(AIAssessment.created_at.desc())).all()


def latest_completed_assessment(db: Session, analysis_id: str):
    return db.scalar(select(AIAssessment).where(AIAssessment.analysis_id == analysis_id,
                                                AIAssessment.status == "completed")
                     .order_by(AIAssessment.created_at.desc()).limit(1))


def asset_for(db: Session, analysis: Analysis) -> Asset | None:
    return db.get(Asset, analysis.asset_id)


def timeline_events(db: Session, analysis_id: str):
    return db.scalars(select(AuditEvent).where(AuditEvent.target_type == "analysis",
                                               AuditEvent.target_id == analysis_id,
                                               AuditEvent.status == "success")
                      .order_by(AuditEvent.created_at)).all()
