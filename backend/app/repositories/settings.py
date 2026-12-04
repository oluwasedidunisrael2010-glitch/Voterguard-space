from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SystemSetting


def get(db: Session, key: str) -> SystemSetting | None:
    return db.get(SystemSetting, key)


def all_rows(db: Session):
    return db.scalars(select(SystemSetting).where(SystemSetting.scope_type == "system")
                      .order_by(SystemSetting.key)).all()
