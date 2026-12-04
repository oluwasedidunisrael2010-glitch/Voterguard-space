from sqlalchemy import ForeignKey, Index, Text, event, text

from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from app.models.reviews import ImmutableRecordError


class AuditEvent(Base):
    """Append-only audit record."""

    __tablename__ = "audit_events"
    __table_args__ = (
        Index("ix_audit_created", text("created_at DESC")),
        Index("ix_audit_actor", "actor_id", text("created_at DESC")),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    request_id: Mapped[str | None] = mapped_column(Text)
    actor_id: Mapped[str | None] = mapped_column(Text, ForeignKey("users.id"))
    actor_role_snapshot: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    target_type: Mapped[str | None] = mapped_column(Text)
    target_id: Mapped[str | None] = mapped_column(Text)
    case_id: Mapped[str | None] = mapped_column(Text, ForeignKey("cases.id"))
    status: Mapped[str] = mapped_column(Text, nullable=False)
    detail_redacted: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    client_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)


@event.listens_for(AuditEvent, "before_update")
@event.listens_for(AuditEvent, "before_delete")
def _audit_immutable(_mapper, _conn, _target):
    raise ImmutableRecordError("audit events are append-only")
