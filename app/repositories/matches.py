from sqlalchemy import case as sa_case, select
from sqlalchemy.orm import Session, aliased

from app.models import Analysis, Asset, Match, ReferenceImage
from app.repositories.base import paginate

_PRIORITY_ORDER = sa_case((Match.screening_priority == "High", 0), (Match.screening_priority == "Medium", 1),
                          else_=2)


def get(db: Session, match_id: str) -> Match | None:
    return db.get(Match, match_id)


def get_pair(db: Session, analysis_id: str, reference_id: str) -> Match | None:
    return db.scalar(select(Match).where(Match.analysis_id == analysis_id,
                                         Match.reference_image_id == reference_id))


def _base_stmt(scopes: set[str]):
    ca, ra = aliased(Asset), aliased(Asset)
    stmt = (select(Match, Analysis.record_code, ReferenceImage.reference_code, ReferenceImage.label,
                   ReferenceImage.jurisdiction_code, Analysis.asset_id, Analysis.perceptual_hash, ca.sha256_hash,
                   ca.original_filename, ReferenceImage.asset_id, ReferenceImage.perceptual_hash, ra.sha256_hash)
            .join(Analysis, Analysis.id == Match.analysis_id)
            .join(ReferenceImage, ReferenceImage.id == Match.reference_image_id)
            .join(ca, ca.id == Analysis.asset_id)
            .join(ra, ra.id == ReferenceImage.asset_id))
    if "*" not in scopes:
        stmt = stmt.where(ReferenceImage.jurisdiction_code.in_(scopes or {""}))
    return stmt


def list_matches(db: Session, limit: int, offset: int, *, scopes: set[str], review_status=None, statuses=None,
                 analysis_id=None, priority=None, queue_order=False):
    stmt = _base_stmt(scopes)
    if review_status:
        stmt = stmt.where(Match.review_status == review_status)
    if statuses:
        stmt = stmt.where(Match.review_status.in_(statuses))
    if analysis_id:
        stmt = stmt.where(Match.analysis_id == analysis_id)
    if priority:
        stmt = stmt.where(Match.screening_priority == priority)
    stmt = (stmt.order_by(_PRIORITY_ORDER, Match.created_at, Match.id) if queue_order
            else stmt.order_by(Match.created_at.desc(), Match.id))
    return paginate(db, stmt, limit, offset, scalars=False)


def get_with_context(db: Session, match_id: str, scopes: set[str]):
    return db.execute(_base_stmt(scopes).where(Match.id == match_id)).first()


def for_analysis(db: Session, analysis_id: str):
    return db.scalars(select(Match).where(Match.analysis_id == analysis_id)).all()
