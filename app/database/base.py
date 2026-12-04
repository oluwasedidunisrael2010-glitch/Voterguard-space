from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Declarative base. Table definitions mirror alembic/sql/0001_initial.sql exactly."""
