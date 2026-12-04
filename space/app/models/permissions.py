from sqlalchemy import ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Permission(Base):
    __tablename__ = "permissions"
    code: Mapped[str] = mapped_column(Text, primary_key=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class RolePermission(Base):
    __tablename__ = "role_permissions"
    role_id: Mapped[str] = mapped_column(Text, ForeignKey("roles.id"), primary_key=True)
    permission_code: Mapped[str] = mapped_column(Text, ForeignKey("permissions.code"), primary_key=True)
