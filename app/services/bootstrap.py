import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import PERMISSIONS, ROLE_DEFINITIONS
from app.core.utils import new_id
from app.models import Permission, Role, RolePermission
from app.repositories import users as users_repo
from app.schemas.users import RoleAssignment
from app.services import user_service

log = logging.getLogger("voterguard.bootstrap")


def seed_rbac(db: Session) -> None:
    existing_perms = set(db.scalars(select(Permission.code)).all())
    for code, desc in PERMISSIONS.items():
        if code not in existing_perms:
            db.add(Permission(code=code, description=desc))
    db.flush()
    for code, d in ROLE_DEFINITIONS.items():
        role = users_repo.get_role_by_code(db, code)
        if not role:
            role = Role(id=new_id(), code=code, name=d["name"], description=d["description"])
            db.add(role)
            db.flush()
        have = set(db.scalars(select(RolePermission.permission_code).where(RolePermission.role_id == role.id)))
        for p in d["permissions"] - have:
            db.add(RolePermission(role_id=role.id, permission_code=p))
        for p in have - d["permissions"]:
            db.delete(db.get(RolePermission, (role.id, p)))
    db.flush()


def bootstrap_admin(db: Session) -> None:
    s = get_settings()
    if s.bootstrap_admin_email and s.bootstrap_admin_password and users_repo.count_users(db) == 0:
        user_service.create_user(db, None, None, email=s.bootstrap_admin_email, display_name="Administrator",
                                 password=s.bootstrap_admin_password,
                                 roles=[RoleAssignment(role_code="administrator")])
        log.info("bootstrap administrator created")


def run(db: Session) -> None:
    seed_rbac(db)
    bootstrap_admin(db)
    db.commit()
