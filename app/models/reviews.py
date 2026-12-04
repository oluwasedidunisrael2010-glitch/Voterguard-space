from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, Text, event
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class ImmutableRecordError(RuntimeError):
    pass


class Review(Base):
    """Append-only: updates and deletes through the ORM are rejected."""

    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("decision IN ('Confirmed Duplicate','Not Duplicate','Needs More Information','Escalated')"),
        CheckConstraint("length(trim(notes)) > 0"),
        CheckConstraint("is_override IN (0,1)"),
        Index("ix_reviews_match", "match_id", "created_at"),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    match_id: Mapped[str] = mapped_column(Text, ForeignKey("matches.id"), nullable=False)
    reviewer_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"), nullable=False)
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False)
    is_override: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    supersedes_review_id: Mapped[str | None] = mapped_column(Text, ForeignKey("reviews.id"))
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    match_version_at_decision: Mapped[int] = mapped_column(Integer, nullable=False)


@event.listens_for(Review, "before_update")
@event.listens_for(Review, "before_delete")
def _reviews_immutable(_mapper, _conn, _target):
    raise ImmutableRecordError("review history is immutable")
