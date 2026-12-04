from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ORMModel


class AnalysisCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset_id: str
    case_id: str | None = None
    reference_notes: str = Field(default="", max_length=4000)


class AnalysisPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reference_notes: str | None = Field(default=None, max_length=4000)
    reviewer_notes: str | None = Field(default=None, max_length=4000)
    case_id: str | None = None
    archived: bool | None = None
    version: int | None = Field(default=None, ge=1)


class CheckOut(ORMModel):
    id: str
    name: str
    status: str
    detail: str


class FindingOut(ORMModel):
    id: str
    category: str
    severity: str
    summary: str
    detail: str


class AIAssessmentOut(BaseModel):
    id: str
    analysis_id: str
    provider: str
    model_name: str
    model_version: str
    assessment: str
    confidence: float | None
    confidence_semantics: str
    limitations: list[str]
    status: str
    processing_time_ms: int | None
    assessed_at: str | None
    created_at: str
    raw_result: Any | None = None
    advisory_only: bool = True


class AIAssessmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task: str = Field(default="technical_advisory", max_length=64)


class TimelineEntry(BaseModel):
    timestamp: str
    event: str
    actor_id: str | None = None
    detail: str = ""


class AnalysisSummary(ORMModel):
    sha256_hash: str = ""
    file_name: str = ""
    mime_type: str = ""
    width: int = 0
    height: int = 0
    file_size_bytes: int = 0
    id: str
    record_code: str
    asset_id: str
    case_id: str | None
    perceptual_hash: str
    phash_algorithm: str
    quality: str
    metadata_availability: str
    created_by: str
    created_at: str
    updated_at: str
    version: int
    archived_at: str | None


class AnalysisDetail(AnalysisSummary):
    reference_notes: str
    reviewer_notes: str
    metadata_summary: dict[str, Any]
    checks: list[CheckOut]
    findings: list[FindingOut]
    ai_assessments: list[AIAssessmentOut]
    timeline: list[TimelineEntry]
    notice: str
