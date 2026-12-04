from sqlalchemy import REAL, CheckConstraint, ForeignKey, Index, Integer, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Analysis(Base):
    __tablename__ = "analyses"
    __table_args__ = (
        CheckConstraint("length(perceptual_hash)=16"),
        CheckConstraint("quality IN ('High','Acceptable','Low Quality','Degraded')"),
        Index("ix_analyses_created", text("created_at DESC")),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    record_code: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    asset_id: Mapped[str] = mapped_column(Text, ForeignKey("assets.id"), nullable=False)
    case_id: Mapped[str | None] = mapped_column(Text)
    reference_notes: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    reviewer_notes: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    perceptual_hash: Mapped[str] = mapped_column(Text, nullable=False)
    phash_algorithm: Mapped[str] = mapped_column(Text, nullable=False, default="dhash-64-v1",
                                                 server_default="dhash-64-v1")
    quality: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_availability: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_summary_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}", server_default="{}")
    created_by: Mapped[str] = mapped_column(Text, ForeignKey("users.id"), nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    archived_at: Mapped[str | None] = mapped_column(Text)


class AnalysisCheck(Base):
    __tablename__ = "analysis_checks"
    __table_args__ = (CheckConstraint("status IN ('Pass','Advisory','Warning')"),)
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    analysis_id: Mapped[str] = mapped_column(Text, ForeignKey("analyses.id"), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)


class AnalysisFinding(Base):
    __tablename__ = "analysis_findings"
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    analysis_id: Mapped[str] = mapped_column(Text, ForeignKey("analyses.id"), nullable=False)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)


class AIAssessment(Base):
    __tablename__ = "ai_assessments"
    __table_args__ = (
        CheckConstraint("confidence IS NULL OR (confidence >= 0 AND confidence <= 1)"),
        CheckConstraint("status IN ('pending','completed','unavailable','failed')"),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    analysis_id: Mapped[str] = mapped_column(Text, ForeignKey("analyses.id"), nullable=False)
    provider: Mapped[str] = mapped_column(Text, nullable=False)
    model_name: Mapped[str] = mapped_column(Text, nullable=False)
    model_version: Mapped[str] = mapped_column(Text, nullable=False)
    assessment: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float | None] = mapped_column(REAL)
    confidence_semantics: Mapped[str] = mapped_column(Text, nullable=False)
    limitations_json: Mapped[str] = mapped_column(Text, nullable=False)
    raw_result_json: Mapped[str | None] = mapped_column(Text)
    input_sha256: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    processing_time_ms: Mapped[int | None] = mapped_column(Integer)
    assessed_at: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
