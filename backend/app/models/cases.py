from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, Text, event, text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.reviews import ImmutableRecordError


class Case(Base):
    __tablename__ = "cases"
    __table_args__ = (
        CheckConstraint("status IN ('Open','Pending Review','Escalated','Resolved','Closed')"),
        CheckConstraint("priority IN ('Routine','Elevated','High','Urgent')"),
        Index("ix_cases_status_priority", "status", "priority", text("updated_at DESC")),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    case_number: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    jurisdiction: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(Text, nullable=False)
    lead_investigator_id: Mapped[str | None] = mapped_column(Text, ForeignKey("users.id"))
    created_by: Mapped[str] = mapped_column(Text, ForeignKey("users.id"), nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    closed_at: Mapped[str | None] = mapped_column(Text)


class CaseAnalysis(Base):
    __tablename__ = "case_analyses"
    case_id: Mapped[str] = mapped_column(Text, ForeignKey("cases.id"), primary_key=True)
    analysis_id: Mapped[str] = mapped_column(Text, ForeignKey("analyses.id"), primary_key=True)
    linked_by: Mapped[str] = mapped_column(Text, ForeignKey("users.id"), nullable=False)
    linked_at: Mapped[str] = mapped_column(Text, nullable=False)


class CaseMatch(Base):
    __tablename__ = "case_matches"
    case_id: Mapped[str] = mapped_column(Text, ForeignKey("cases.id"), primary_key=True)
    match_id: Mapped[str] = mapped_column(Text, ForeignKey("matches.id"), primary_key=True)
    linked_by: Mapped[str] = mapped_column(Text, ForeignKey("users.id"), nullable=False)
    linked_at: Mapped[str] = mapped_column(Text, nullable=False)


class CaseNote(Base):
    __tablename__ = "case_notes"
    __table_args__ = (CheckConstraint("length(trim(body)) > 0"),)
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    case_id: Mapped[str] = mapped_column(Text, ForeignKey("cases.id"), nullable=False)
    author_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)


class CaseEvidence(Base):
    __tablename__ = "case_evidence"
    __table_args__ = (
        CheckConstraint("evidence_type IN ('Image Analysis','Match Pair','Metadata Extract','Reviewer Memo')"),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    case_id: Mapped[str] = mapped_column(Text, ForeignKey("cases.id"), nullable=False)
    evidence_type: Mapped[str] = mapped_column(Text, nullable=False)
    reference_id: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    added_by: Mapped[str] = mapped_column(Text, ForeignKey("users.id"), nullable=False)
    added_at: Mapped[str] = mapped_column(Text, nullable=False)


class CaseEvent(Base):
    __tablename__ = "case_events"
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    case_id: Mapped[str] = mapped_column(Text, ForeignKey("cases.id"), nullable=False)
    actor_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"), nullable=False)
    event: Mapped[str] = mapped_column(Text, nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    created_at: Mapped[str] = mapped_column(Text, nullable=False)


@event.listens_for(CaseEvent, "before_update")
@event.listens_for(CaseEvent, "before_delete")
def _case_events_immutable(_mapper, _conn, _target):
    raise ImmutableRecordError("case events are append-only")
