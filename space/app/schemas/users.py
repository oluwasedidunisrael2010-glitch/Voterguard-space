from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.common import ORMModel


class RoleAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role_code: str
    jurisdiction_scope: str = Field(default="*", min_length=1, max_length=64)

    @field_validator("jurisdiction_scope")
    @classmethod
    def _norm(cls, v: str) -> str:
        return v.strip().upper() if v.strip() != "*" else "*"


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=12, max_length=256)
    title: str | None = Field(default=None, max_length=120)
    department: str | None = Field(default=None, max_length=120)
    roles: list[RoleAssignment] = Field(default_factory=list)


class UserUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    title: str | None = Field(default=None, max_length=120)
    department: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None
    password: str | None = Field(default=None, min_length=12, max_length=256)


class RolesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    roles: list[RoleAssignment]


class DirectoryEntry(BaseModel):
    id: str
    display_name: str
    title: str | None = None
    department: str | None = None
    roles: list[str] = []


class UserOut(ORMModel):
    id: str
    email: str
    display_name: str
    title: str | None = None
    department: str | None = None
    is_active: bool
    created_at: str
    updated_at: str
    last_active_at: str | None = None
    roles: list[RoleAssignment] = []
