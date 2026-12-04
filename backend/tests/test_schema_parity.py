import sqlite3
from pathlib import Path

from sqlalchemy import create_engine

import app.models  # noqa: F401
from app.database.base import Base

SQL = Path(__file__).resolve().parent.parent / "alembic" / "sql" / "0001_initial.sql"


def _columns(conn):
    out = {}
    for (name,) in conn.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'"):
        out[name] = {r[1]: (r[2].upper(), r[5] > 0) for r in conn.execute(f"pragma table_info({name})")}
    return out


def _indexes(conn):
    return {n for (n,) in conn.execute("select name from sqlite_master where type='index' and name like 'ix_%'")}


def test_models_match_reference_schema(tmp_path):
    ref = sqlite3.connect(":memory:")
    ref.executescript(SQL.read_text())
    model_db = tmp_path / "m.db"
    Base.metadata.create_all(create_engine(f"sqlite:///{model_db}"))
    mod = sqlite3.connect(model_db)
    ref_cols, mod_cols = _columns(ref), _columns(mod)
    assert set(ref_cols) == set(mod_cols)
    for table, cols in ref_cols.items():
        assert set(cols) == set(mod_cols[table]), table
        for col, (ctype, is_pk) in cols.items():
            assert mod_cols[table][col] == (ctype, is_pk), f"{table}.{col}"
    assert _indexes(ref) == _indexes(mod)


def test_alembic_migration_creates_reference_schema(tmp_path, monkeypatch):
    from alembic import command
    from alembic.config import Config
    import importlib
    root = Path(__file__).resolve().parent.parent
    db = tmp_path / "mig.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db}")
    from app.core import config
    config.get_settings.cache_clear()
    try:
        cfg = Config(str(root / "alembic.ini"))
        cfg.set_main_option("script_location", str(root / "alembic"))
        command.upgrade(cfg, "head")
        conn = sqlite3.connect(db)
        ref = sqlite3.connect(":memory:")
        ref.executescript(SQL.read_text())
        assert _columns(conn).keys() - {"alembic_version"} == _columns(ref).keys()
        command.downgrade(cfg, "base")
        left = {r[0] for r in sqlite3.connect(db).execute(
            "select name from sqlite_master where type='table' and name not like 'sqlite_%'")}
        assert left <= {"alembic_version"}
    finally:
        config.get_settings.cache_clear()
