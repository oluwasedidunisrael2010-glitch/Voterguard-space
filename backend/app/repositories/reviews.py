from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Review


def for_match(db: Session, match_id: str):
    return db.scalars(select(Review).where(Review.match_id == match_id)
                      .order_by(Review.created_at, Review.id)).all()


def latest(db: Session, match_id: str) -> Review | None:
    return db.scalar(select(Review).where(Review.match_id == match_id)
                     .order_by(Review.created_at.desc(), Review.id.desc()).limit(1))


def get(db: Session, review_id: str) -> Review | None:
    return db.get(Review, review_id)
