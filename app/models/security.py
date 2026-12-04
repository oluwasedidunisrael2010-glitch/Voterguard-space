from sqlalchemy import CheckConstraint, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class SecurityEvent(Base):
    __tablename__ = "security_events"
    __table_args__ = (CheckConstraint("severity IN ('Info','Warning','Critical')"),)
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    actor_id: Mapped[str | None] = mapped_column(Text, ForeignKey("users.id"))
    event_type: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    message_redacted: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)


class SecurityEventAcknowledgement(Base):
    __tablename__ = "security_event_acknowledgements"
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    security_event_id: Mapped[str] = mapped_column(Text, ForeignKey("security_events.id"), nullable=False)
    acknowledged_by: Mapped[str] = mapped_column(Text, ForeignKey("users.id"), nullable=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    acknowledged_at: Mapped[str] = mapped_column(Text, nullable=False)
