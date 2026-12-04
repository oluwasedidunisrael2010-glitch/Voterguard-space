from dataclasses import dataclass, field

from app.models import User


@dataclass
class RequestContext:
    request_id: str | None = None
    client_id: str | None = None
    ip: str | None = None


@dataclass
class Principal:
    user: User
    roles: list[str]
    permissions: set[str]
    scopes: set[str]
    session_id: str
    session_expires_at: str
    extra: dict = field(default_factory=dict)

    @property
    def id(self) -> str:
        return self.user.id

    def has(self, permission: str) -> bool:
        return permission in self.permissions

    def can_access_jurisdiction(self, code: str | None) -> bool:
        return "*" in self.scopes or (code or "").upper() in self.scopes
