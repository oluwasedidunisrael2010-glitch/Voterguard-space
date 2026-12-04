from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ORMModel


class ScreeningRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    analysis_id: str
    jurisdiction_codes: list[str] | None = None
    max_hamming_distance: int | None = Field(default=None, ge=0, le=64)
    limit: int = Field(default=25, ge=1, le=200)


class MatchOut(ORMModel):
    id: str
    match_code: str
    analysis_id: str
    analysis_record_code: str
    reference_image_id: str
    reference_code: str
    reference_label: str
    jurisdiction_code: str
    match_type: str
    similarity_score: float
    hamming_distance: int
    algorithm_version: str
    screening_priority: str
    review_status: str
    hash_findings: str
    metadata_findings: str
    ai_findings: str
    created_at: str
    updated_at: str
    version: int
    candidate_asset_id: str = ""
    reference_asset_id: str = ""
    candidate_sha256: str = ""
    reference_sha256: str = ""
    candidate_phash: str = ""
    reference_phash: str = ""
    candidate_file_name: str = ""
    notice: str


class ScreeningResult(BaseModel):
    analysis_id: str
    candidates_evaluated: int
    threshold: int
    matches: list[MatchOut]
    notice: str
