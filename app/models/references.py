from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class ReferenceImage(Base):
    __tablename__ = "reference_images"
    __table_args__ = (
        CheckConstraint("length(perceptual_hash)=16"),
        CheckConstraint("status IN ('Active','Flagged for Review','Archived')"),
        Index("ix_reference_scope_status", "jurisdiction_code", "status"),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    reference_code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    asset_id: Mapped[str] = mapped_column(Text, ForeignKey("assets.id"), nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    jurisdiction_code: Mapped[str] = mapped_column(Text, nullable=False)
    perceptual_hash: Mapped[str] = mapped_column(Text, nullable=False)
    phash_algorithm: Mapped[str] = mapped_column(Text, nullable=False, default="dhash-64-v1",
                                                 server_default="dhash-64-v1")
    quality: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_availability: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    added_by: Mapped[str] = mapped_column(Text, ForeignKey("users.id"), nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    archived_at: Mapped[str | None] = mapped_column(Text)
