from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.constants import REVIEW_DECISIONS
from app.schemas.common import ORMModel


class ReviewCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: str
    notes: str = Field(min_length=1, max_length=4000)
    match_version: int | None = Field(default=None, ge=1)

    @field_validator("decision")
    @classmethod
    def _decision(cls, v: str) -> str:
        if v not in REVIEW_DECISIONS:
            raise ValueError(f"decision must be one of {REVIEW_DECISIONS}")
        return v

    @field_validator("notes")
    @classmethod
    def _notes(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("notes are required")
        return v.strip()


class EscalationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    notes: str = Field(min_length=1, max_length=4000)
    match_version: int | None = Field(default=None, ge=1)

    @field_validator("notes")
    @classmethod
    def _notes(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("notes are required")
        return v.strip()


class ReviewOut(ORMModel):
    id: str
    match_id: str
    reviewer_id: str
    decision: str
    notes: str
    is_override: bool
    supersedes_review_id: str | None
    created_at: str
    match_version_at_decision: int


class ReviewResult(BaseModel):
    review: ReviewOut
    match_review_status: str
    match_version: int
    notice: str
