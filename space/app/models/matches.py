from sqlalchemy import REAL, CheckConstraint, ForeignKey, Index, Integer, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Match(Base):
    __tablename__ = "matches"
    __table_args__ = (
        CheckConstraint("similarity_score >= 0 AND similarity_score <= 100"),
        CheckConstraint("hamming_distance >= 0 AND hamming_distance <= 64"),
        UniqueConstraint("analysis_id", "reference_image_id"),
        Index("ix_matches_status", "review_status", text("created_at DESC")),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    match_code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    analysis_id: Mapped[str] = mapped_column(Text, ForeignKey("analyses.id"), nullable=False)
    reference_image_id: Mapped[str] = mapped_column(Text, ForeignKey("reference_images.id"), nullable=False)
    match_type: Mapped[str] = mapped_column(Text, nullable=False)
    similarity_score: Mapped[float] = mapped_column(REAL, nullable=False)
    hamming_distance: Mapped[int] = mapped_column(Integer, nullable=False)
    algorithm_version: Mapped[str] = mapped_column(Text, nullable=False)
    screening_priority: Mapped[str] = mapped_column(Text, nullable=False)
    review_status: Mapped[str] = mapped_column(Text, nullable=False, default="Pending", server_default="Pending")
    hash_findings: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    metadata_findings: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    ai_findings: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
