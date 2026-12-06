from collections.abc import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import settings

DATABASE_URL = f"sqlite:///{settings.db_path.as_posix()}"

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False,
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_sqlite_migrations(bind_engine=engine) -> None:
    """Apply lightweight additive SQLite column upgrades so existing local DBs stay compatible."""
    with bind_engine.begin() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(tasks)")).fetchall()}
        if not cols:
            return
        if "layers_json" not in cols:
            conn.execute(text("ALTER TABLE tasks ADD COLUMN layers_json TEXT DEFAULT '[]'"))
        if "checkpoint_json" not in cols:
            conn.execute(text("ALTER TABLE tasks ADD COLUMN checkpoint_json TEXT DEFAULT '{}'"))
        if "report_path" not in cols:
            conn.execute(text("ALTER TABLE tasks ADD COLUMN report_path TEXT"))
