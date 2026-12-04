from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class SyncDevice(Base):
    __tablename__ = "sync_devices"
    __table_args__ = (CheckConstraint("is_revoked IN (0,1)"),)
    client_id: Mapped[str] = mapped_column(Text, primary_key=True)
    user_id: Mapped[str] = mapped_column(Text, ForeignKey("users.id"), nullable=False)
    device_label: Mapped[str | None] = mapped_column(Text)
    last_seen_at: Mapped[str] = mapped_column(Text, nullable=False)
    last_pulled_cursor: Mapped[str | None] = mapped_column(Text)
    is_revoked: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")


class SyncOperationReceipt(Base):
    __tablename__ = "sync_operation_receipts"
    __table_args__ = (
        UniqueConstraint("client_id", "idempotency_key"),
        Index("ix_sync_receipts_status", "status", "created_at"),
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    client_id: Mapped[str] = mapped_column(Text, ForeignKey("sync_devices.client_id"), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(Text, nullable=False)
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False)
    response_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(Text, nullable=False)
