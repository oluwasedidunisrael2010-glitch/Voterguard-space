from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ORMModel


class AcknowledgementCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    notes: str = Field(default="", max_length=2000)


class AcknowledgementOut(ORMModel):
    id: str
    security_event_id: str
    acknowledged_by: str
    notes: str
    acknowledged_at: str


class SecurityEventOut(ORMModel):
    id: str
    actor_id: str | None
    event_type: str
    severity: str
    source: str
    message_redacted: str
    created_at: str
    acknowledged: bool = False
    acknowledgements: list[AcknowledgementOut] = []
