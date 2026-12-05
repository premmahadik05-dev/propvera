"""Alembic environment. Uses app.config.DATABASE_URL (or an engine passed in by app.db.run_migrations)."""
from alembic import context

from app import config, models  # noqa: F401  (models register on Base.metadata)
from app.db import Base, make_engine

target_metadata = Base.metadata


def _engine():
    eng = context.config.attributes.get("engine")
    return eng if eng is not None else make_engine(config.DATABASE_URL)


def run_migrations_offline() -> None:
    context.configure(url=str(_engine().url), target_metadata=target_metadata, literal_binds=True,
                      render_as_batch=True, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    eng = _engine()
    with eng.connect() as connection:
        sqlite = connection.dialect.name == "sqlite"
        if sqlite:
            # SQLite "batch" migrations rebuild a table (create, copy, drop, rename). With foreign keys enforced, dropping a
            # table that other tables point at fails. The SQLite documentation's procedure is: switch enforcement off, migrate,
            # check integrity, switch it back on. (The pragma only works outside a transaction.)
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        context.configure(connection=connection, target_metadata=target_metadata, render_as_batch=True,
                          compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
        connection.commit()
        if sqlite:
            bad = connection.exec_driver_sql("PRAGMA foreign_key_check").fetchall()
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
            if bad:
                raise RuntimeError(f"Migration left {len(bad)} broken foreign-key reference(s): {bad[:3]}")


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
