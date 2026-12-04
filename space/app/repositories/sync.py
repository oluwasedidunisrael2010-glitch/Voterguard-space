from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import SyncDevice, SyncOperationReceipt


def get_device(db: Session, client_id: str) -> SyncDevice | None:
    return db.get(SyncDevice, client_id)


def get_receipt(db: Session, client_id: str, key: str) -> SyncOperationReceipt | None:
    return db.scalar(select(SyncOperationReceipt).where(SyncOperationReceipt.client_id == client_id,
                                                        SyncOperationReceipt.idempotency_key == key))


def pending_conflicts(db: Session, client_id: str) -> int:
    return db.scalar(select(func.count()).select_from(SyncOperationReceipt).where(
        SyncOperationReceipt.client_id == client_id, SyncOperationReceipt.status == "conflict")) or 0
