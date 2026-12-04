from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.constants import REFERENCE_STATUSES
from app.schemas.common import ORMModel


class ReferenceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset_id: str
    label: str = Field(min_length=1, max_length=200)
    jurisdiction_code: str = Field(min_length=1, max_length=64)
    notes: str = Field(default="", max_length=4000)

    @field_validator("jurisdiction_code")
    @classmethod
    def _norm(cls, v: str) -> str:
        return v.strip().upper()


class ReferencePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str | None = Field(default=None, min_length=1, max_length=200)
    notes: str | None = Field(default=None, max_length=4000)
    status: str | None = None
    version: int | None = Field(default=None, ge=1)

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        if v is not None and v not in REFERENCE_STATUSES:
            raise ValueError(f"status must be one of {REFERENCE_STATUSES}")
        return v


class ReferenceOut(ORMModel):
    sha256_hash: str = ""
    file_name: str = ""
    width: int = 0
    height: int = 0
    file_size_bytes: int = 0
    id: str
    reference_code: str
    asset_id: str
    label: str
    jurisdiction_code: str
    perceptual_hash: str
    phash_algorithm: str
    quality: str
    metadata_availability: str
    status: str
    notes: str
    added_by: str
    created_at: str
    updated_at: str
    version: int
    archived_at: str | None
