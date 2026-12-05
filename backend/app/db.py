from __future__ import annotations

from pathlib import Path

from sqlalchemy import MetaData, create_engine, event, inspect
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from . import config

NAMING = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING)


def make_engine(url: str):
    kwargs = {"pool_pre_ping": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 30}
    eng = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def _fk_on(dbapi_conn, _rec):  # enforce foreign keys in SQLite
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.close()
    return eng


engine = make_engine(config.DATABASE_URL)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class LegacyDatabaseError(RuntimeError):
    pass


def run_migrations(eng=None) -> None:
    """Bring the database to the latest Alembic revision (creates it on first run)."""
    from alembic import command
    from alembic.config import Config

    eng = eng or engine
    tables = set(inspect(eng).get_table_names())
    if "organizations" in tables and "alembic_version" not in tables:
        raise LegacyDatabaseError(
            "This database was created by Propvera v1 (before migrations existed). v1 held demo data only: "
            "stop Propvera, delete the file data\\propvera.db, and start again to create a fresh database.")
    cfg = Config(str(config.BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(config.BACKEND_DIR / "alembic"))
    cfg.attributes["engine"] = eng
    command.upgrade(cfg, "head")


def init_db(eng=None) -> None:
    run_migrations(eng)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ping(eng=None) -> bool:
    from sqlalchemy import text
    try:
        with (eng or engine).connect() as c:
            c.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
