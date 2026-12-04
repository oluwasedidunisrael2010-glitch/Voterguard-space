from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationFailed
from app.core.security import hash_password
from app.core.utils import new_id, now_iso
from app.models import AuthSession, User, UserRole
from app.repositories import users as repo
from app.services import audit_service
from app.services.context import Principal, RequestContext


def _apply_roles(db: Session, user: User, assignments: list, granted_by: str | None) -> None:
    seen = set()
    repo.clear_roles(db, user.id)
    db.flush()
    for a in assignments:
        role = repo.get_role_by_code(db, a.role_code)
        if not role:
            raise ValidationFailed(f"Unknown role '{a.role_code}'")
        key = (role.id, a.jurisdiction_scope)
        if key in seen:
            continue
        seen.add(key)
        db.add(UserRole(user_id=user.id, role_id=role.id, jurisdiction_scope=a.jurisdiction_scope,
                        granted_by=granted_by, granted_at=now_iso()))
    db.flush()


def user_view(db: Session, user: User) -> dict:
    return {"id": user.id, "email": user.email, "display_name": user.display_name, "title": user.title,
            "department": user.department, "is_active": bool(user.is_active), "created_at": user.created_at,
            "updated_at": user.updated_at, "last_active_at": user.last_active_at,
            "roles": [{"role_code": c, "jurisdiction_scope": s or "*"} for c, s in repo.assignments(db, user.id)]}


def create_user(db: Session, ctx: RequestContext | None, principal: Principal | None, *, email: str,
                display_name: str, password: str, title=None, department=None, roles: list | None = None) -> User:
    if repo.get_by_email(db, email):
        raise ConflictError("A user with this email already exists")
    now = now_iso()
    user = User(id=new_id(), email=email.strip(), display_name=display_name.strip(), title=title,
                department=department, password_hash=hash_password(password), is_active=1, created_at=now,
                updated_at=now)
    db.add(user)
    db.flush()
    _apply_roles(db, user, roles or [], principal.id if principal else None)
    audit_service.record(db, ctx, principal, "user", "user.create", target_type="user", target_id=user.id,
                         detail=f"roles={[r.role_code for r in roles or []]}")
    return user


def update_user(db: Session, ctx: RequestContext, principal: Principal, user_id: str, *, display_name=None,
                title=None, department=None, is_active=None, password=None, fields_set: set[str]) -> User:
    user = repo.get(db, user_id)
    if not user:
        raise NotFoundError("User not found")
    if is_active is False and user.id == principal.id:
        raise ValidationFailed("You cannot deactivate your own account")
    changed = []
    if display_name is not None:
        user.display_name = display_name.strip()
        changed.append("display_name")
    if "title" in fields_set:
        user.title = title
        changed.append("title")
    if "department" in fields_set:
        user.department = department
        changed.append("department")
    if is_active is not None:
        user.is_active = 1 if is_active else 0
        changed.append("is_active")
        if not is_active:
            _revoke_all(db, user.id)
    if password is not None:
        user.password_hash = hash_password(password)
        _revoke_all(db, user.id)
        changed.append("password")
    user.updated_at = now_iso()
    audit_service.record(db, ctx, principal, "user", "user.update", target_type="user", target_id=user.id,
                         detail=f"fields={changed}")
    db.flush()
    return user


def set_roles(db: Session, ctx: RequestContext, principal: Principal, user_id: str, assignments: list) -> User:
    user = repo.get(db, user_id)
    if not user:
        raise NotFoundError("User not found")
    if user.id == principal.id and not any(a.role_code == "administrator" for a in assignments):
        raise ValidationFailed("You cannot remove your own administrator role")
    _apply_roles(db, user, assignments, principal.id)
    user.updated_at = now_iso()
    audit_service.record(db, ctx, principal, "user", "user.roles.set", target_type="user", target_id=user.id,
                         detail=f"roles={[(a.role_code, a.jurisdiction_scope) for a in assignments]}")
    return user


def _revoke_all(db: Session, user_id: str) -> None:
    from sqlalchemy import select
    now = now_iso()
    for s in db.scalars(select(AuthSession).where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))):
        s.revoked_at = now
