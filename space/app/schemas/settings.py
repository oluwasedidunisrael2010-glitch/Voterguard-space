from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SettingUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: Any
    version: int | None = Field(default=None, ge=1)


class SettingOut(BaseModel):
    key: str
    value: Any
    version: int
    updated_at: str | None = None
    updated_by: str | None = None
    is_default: bool = False
