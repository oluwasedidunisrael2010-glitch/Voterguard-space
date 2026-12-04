from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Asset, ReferenceImage
from app.repositories.base import paginate


def get(db: Session, ref_id: str) -> ReferenceImage | None:
    return db.get(ReferenceImage, ref_id)


def list_references(db: Session, limit: int, offset: int, *, scopes: set[str], jurisdiction_code=None, status=None,
                    q=None, include_archived=False):
    stmt = select(ReferenceImage).order_by(ReferenceImage.created_at.desc(), ReferenceImage.id)
    if "*" not in scopes:
        stmt = stmt.where(ReferenceImage.jurisdiction_code.in_(scopes or {""}))
    if jurisdiction_code:
        stmt = stmt.where(ReferenceImage.jurisdiction_code == jurisdiction_code.upper())
    if status:
        stmt = stmt.where(ReferenceImage.status == status)
    elif not include_archived:
        stmt = stmt.where(ReferenceImage.status != "Archived")
    if q:
        stmt = stmt.where(ReferenceImage.label.like(f"%{q.strip()}%"))
    return paginate(db, stmt, limit, offset)


def screening_candidates(db: Session, *, scopes: set[str], jurisdiction_codes: list[str] | None):
    stmt = (select(ReferenceImage, Asset.sha256_hash).join(Asset, Asset.id == ReferenceImage.asset_id)
            .where(ReferenceImage.status != "Archived", Asset.deleted_at.is_(None)))
    if "*" not in scopes:
        stmt = stmt.where(ReferenceImage.jurisdiction_code.in_(scopes or {""}))
    if jurisdiction_codes:
        stmt = stmt.where(ReferenceImage.jurisdiction_code.in_([j.upper() for j in jurisdiction_codes]))
    return db.execute(stmt).all()
