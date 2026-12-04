from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.constants import CASE_PRIORITIES, CASE_STATUSES, EVIDENCE_TYPES
from app.schemas.common import ORMModel


class CaseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(default="", max_length=4000)
    jurisdiction: str = Field(min_length=1, max_length=64)
    priority: str = "Routine"
    lead_investigator_id: str | None = None
    analysis_ids: list[str] = Field(default_factory=list, max_length=100)
    match_ids: list[str] = Field(default_factory=list, max_length=100)

    @field_validator("jurisdiction")
    @classmethod
    def _j(cls, v: str) -> str:
        return v.strip().upper()

    @field_validator("priority")
    @classmethod
    def _p(cls, v: str) -> str:
        if v not in CASE_PRIORITIES:
            raise ValueError(f"priority must be one of {CASE_PRIORITIES}")
        return v


class CasePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=1, max_length=200)
    summary: str | None = Field(default=None, max_length=4000)
    status: str | None = None
    priority: str | None = None
    lead_investigator_id: str | None = None
    link_analysis_ids: list[str] = Field(default_factory=list, max_length=100)
    link_match_ids: list[str] = Field(default_factory=list, max_length=100)
    version: int | None = Field(default=None, ge=1)

    @field_validator("status")
    @classmethod
    def _s(cls, v):
        if v is not None and v not in CASE_STATUSES:
            raise ValueError(f"status must be one of {CASE_STATUSES}")
        return v

    @field_validator("priority")
    @classmethod
    def _p(cls, v):
        if v is not None and v not in CASE_PRIORITIES:
            raise ValueError(f"priority must be one of {CASE_PRIORITIES}")
        return v


class CaseNoteCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(min_length=1, max_length=8000)

    @field_validator("body")
    @classmethod
    def _b(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("note body is required")
        return v.strip()


class EvidenceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    evidence_type: str
    reference_id: str
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(default="", max_length=4000)

    @field_validator("evidence_type")
    @classmethod
    def _t(cls, v: str) -> str:
        if v not in EVIDENCE_TYPES:
            raise ValueError(f"evidence_type must be one of {EVIDENCE_TYPES}")
        return v


class CaseSummary(ORMModel):
    id: str
    case_number: str
    title: str
    summary: str
    jurisdiction: str
    status: str
    priority: str
    lead_investigator_id: str | None
    created_by: str
    created_at: str
    updated_at: str
    version: int
    closed_at: str | None


class CaseNoteOut(ORMModel):
    id: str
    case_id: str
    author_id: str
    body: str
    created_at: str


class EvidenceOut(ORMModel):
    id: str
    case_id: str
    evidence_type: str
    reference_id: str
    title: str
    summary: str
    added_by: str
    added_at: str


class CaseEventOut(ORMModel):
    id: str
    case_id: str
    actor_id: str
    event: str
    detail: str
    created_at: str


class CaseDetail(CaseSummary):
    events: list[CaseEventOut] = []
    analysis_ids: list[str]
    match_ids: list[str]
    notes: list[CaseNoteOut]
    evidence: list[EvidenceOut]
    notice: str
