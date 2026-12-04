from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import Permission, Role, RolePermission, User, UserRole
from app.repositories.base import paginate


def get(db: Session, user_id: str) -> User | None:
    return db.get(User, user_id)


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.strip()))


def list_users(db: Session, limit: int, offset: int, q: str | None = None):
    stmt = select(User).order_by(User.created_at.desc())
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(User.email.like(like) | User.display_name.like(like))
    return paginate(db, stmt, limit, offset)


def get_role_by_code(db: Session, code: str) -> Role | None:
    return db.scalar(select(Role).where(Role.code == code))


def assignments(db: Session, user_id: str) -> list[tuple[str, str | None]]:
    rows = db.execute(select(Role.code, UserRole.jurisdiction_scope).join(UserRole, UserRole.role_id == Role.id)
                      .where(UserRole.user_id == user_id).order_by(Role.code)).all()
    return [(r[0], r[1]) for r in rows]


def permissions_for(db: Session, role_codes: list[str]) -> set[str]:
    if not role_codes:
        return set()
    rows = db.scalars(select(RolePermission.permission_code).join(Role, Role.id == RolePermission.role_id)
                      .where(Role.code.in_(role_codes))).all()
    return set(rows)


def clear_roles(db: Session, user_id: str) -> None:
    db.execute(delete(UserRole).where(UserRole.user_id == user_id))


def count_users(db: Session) -> int:
    from sqlalchemy import func
    return db.scalar(select(func.count()).select_from(User)) or 0


def all_permission_codes(db: Session) -> set[str]:
    return set(db.scalars(select(Permission.code)).all())
