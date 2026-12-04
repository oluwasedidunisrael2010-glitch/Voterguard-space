from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ORMModel


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=256)
    client_id: str | None = Field(default=None, max_length=128)


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refresh_token: str = Field(min_length=10, max_length=512)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_expires_at: str


class UserBrief(ORMModel):
    id: str
    email: str
    display_name: str
    title: str | None = None
    department: str | None = None
    is_active: bool


class SessionInfo(BaseModel):
    user: UserBrief
    roles: list[str]
    permissions: list[str]
    jurisdiction_scopes: list[str]
    session_id: str
    session_expires_at: str
    notice: str
