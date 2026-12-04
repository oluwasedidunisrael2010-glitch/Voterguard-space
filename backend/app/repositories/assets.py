from sqlalchemy.orm import Session

from app.models import Asset


def get(db: Session, asset_id: str) -> Asset | None:
    a = db.get(Asset, asset_id)
    return a if a and a.deleted_at is None else None
