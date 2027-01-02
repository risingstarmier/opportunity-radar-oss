from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import DATA_DIR, DESKTOP_PROTECTED, database_url


class Base(DeclarativeBase):
    pass


def _make_engine(url: str | None = None):
    effective = url or database_url()
    is_sqlite = effective.startswith("sqlite")
    if effective.startswith("sqlite:///"):
        db_path = Path(effective.removeprefix("sqlite:///"))
        if not db_path.is_absolute():
            db_path = Path.cwd() / db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
    connect_args = {"check_same_thread": False, "timeout": 15} if is_sqlite else {}
    eng = create_engine(effective, connect_args=connect_args, future=True)

    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA synchronous=NORMAL")
                cursor.execute("PRAGMA busy_timeout=15000")
                cursor.execute("PRAGMA foreign_keys=ON")
            finally:
                cursor.close()

    return eng


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

_OPPORTUNITY_MIGRATIONS: list[tuple[str, str]] = [
    ("content_hash", "VARCHAR(64) NOT NULL DEFAULT ''"),
    ("enriched_hash", "VARCHAR(64) NOT NULL DEFAULT ''"),
    ("zh_title", "TEXT NOT NULL DEFAULT ''"),
    ("zh_oneliner", "TEXT NOT NULL DEFAULT ''"),
    ("funding_tier", "VARCHAR(24) NOT NULL DEFAULT 'unknown'"),
    ("stage_tags", "JSON NOT NULL DEFAULT '[]'"),
    ("red_flags", "JSON NOT NULL DEFAULT '[]'"),
    ("fit_label", "VARCHAR(24) NOT NULL DEFAULT ''"),
    ("fit_reason", "TEXT NOT NULL DEFAULT ''"),
    ("evidence_quote", "TEXT NOT NULL DEFAULT ''"),
    ("action_checklist", "JSON NOT NULL DEFAULT '[]'"),
    ("also_platforms", "JSON NOT NULL DEFAULT '[]'"),
    ("enriched_at", "DATETIME"),
    ("user_status", "VARCHAR(24) NOT NULL DEFAULT 'new'"),
    ("user_note", "TEXT NOT NULL DEFAULT ''"),
    ("detail_text", "TEXT NOT NULL DEFAULT ''"),
    ("detail_fetched_at", "DATETIME"),
    ("heat_tier", "VARCHAR(16) NOT NULL DEFAULT 'L1_cold'"),
    ("heat_score", "INTEGER NOT NULL DEFAULT 50"),
    ("signal_count", "INTEGER NOT NULL DEFAULT 1"),
    ("heat_reasons", "JSON NOT NULL DEFAULT '[]'"),
    ("subfield", "VARCHAR(32) NOT NULL DEFAULT ''"),
    ("subfield_label", "VARCHAR(64) NOT NULL DEFAULT ''"),
    ("employment_meta", "JSON NOT NULL DEFAULT '{}'"),
]


def _migrate_sqlite_columns() -> None:
    if not str(engine.url).startswith("sqlite"):
        return
    with engine.begin() as conn:
        cols = {
            str(row[1])
            for row in conn.execute(text("PRAGMA table_info(opportunities)")).fetchall()
        }
        if not cols:
            return
        for col_name, col_ddl in _OPPORTUNITY_MIGRATIONS:
            if col_name not in cols:
                conn.execute(text(f"ALTER TABLE opportunities ADD COLUMN {col_name} {col_ddl}"))


def init_db() -> None:
    from . import models  # noqa: F401

    if DESKTOP_PROTECTED:
        from .desktop_secrets import protect_existing

        protect_existing(DATA_DIR / "opportunity_radar.db")
        for snapshot in (DATA_DIR / "backups").glob("radar-*.db"):
            protect_existing(snapshot)
    Base.metadata.create_all(bind=engine)
    _migrate_sqlite_columns()
    from .search_index import initialize

    initialize(engine)


def get_db() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
