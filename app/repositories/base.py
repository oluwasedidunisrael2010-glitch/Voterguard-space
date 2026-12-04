from sqlalchemy import func, select
from sqlalchemy.orm import Session


def paginate(db: Session, stmt, limit: int, offset: int, *, scalars: bool = True):
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    result = db.execute(stmt.limit(limit).offset(offset))
    rows = result.scalars().all() if scalars else result.all()
    return rows, total
