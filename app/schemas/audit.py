from app.schemas.common import ORMModel


class AuditEventOut(ORMModel):
    id: str
    request_id: str | None
    actor_id: str | None
    actor_role_snapshot: str | None
    category: str
    action: str
    target_type: str | None
    target_id: str | None
    case_id: str | None
    status: str
    detail_redacted: str
    client_id: str | None
    created_at: str
