from collections.abc import Generator
import logging
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.engine.url import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

logger = logging.getLogger(__name__)

EXPECTED_SUPABASE_POOLER_HOST = "aws-0-ap-south-1.pooler.supabase.com"
EXPECTED_SUPABASE_POOLER_USERNAME = "postgres.docfvzonlwayuyprudlb"


def normalize_database_url(database_url: str) -> str:
    """Normalize postgres:// and postgresql:// URLs to postgresql+psycopg://.

    Explicit SQLAlchemy driver schemes (e.g., postgresql+psycopg://,
    postgresql+pg8000://) and all SQLite URLs are returned unchanged.
    """
    cleaned = database_url.strip()
    if cleaned.startswith("postgres://"):
        return f"postgresql+psycopg://{cleaned[len('postgres://'):]}"
    if cleaned.startswith("postgresql://"):
        return f"postgresql+psycopg://{cleaned[len('postgresql://'):]}"
    return cleaned


def _log_engine_connection_diagnostics(normalized_url: str) -> None:
    """Temporary safe startup diagnostic logging (booleans + driver only; never logs secrets or usernames)."""
    try:
        parsed_url = make_url(normalized_url)
    except Exception as exc:
        logger.warning(
            "Database engine init diagnostic: unable to parse DATABASE_URL (%s)",
            type(exc).__name__,
        )
        return

    username = parsed_url.username or ""
    host = parsed_url.host
    driver = parsed_url.drivername

    parsed_username_is_postgres = username == "postgres"
    parsed_username_has_project_ref = "." in username and bool(username.split(".", 1)[1])
    parsed_username_matches_expected_project_ref = username == EXPECTED_SUPABASE_POOLER_USERNAME
    parsed_host_matches_expected_pooler = host == EXPECTED_SUPABASE_POOLER_HOST

    logger.warning(
        "Database engine init diagnostic: driver=%s "
        "parsed_username_is_postgres=%s "
        "parsed_username_has_project_ref=%s "
        "parsed_username_matches_expected_project_ref=%s "
        "parsed_host_matches_expected_pooler=%s",
        driver,
        parsed_username_is_postgres,
        parsed_username_has_project_ref,
        parsed_username_matches_expected_project_ref,
        parsed_host_matches_expected_pooler,
    )


def _build_engine(database_url: str) -> Engine:
    normalized_url = normalize_database_url(database_url)
    is_sqlite = normalized_url.startswith("sqlite")
    kwargs: dict[str, Any] = {"future": True}
    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False}
    else:
        kwargs["pool_pre_ping"] = True
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 20

    _log_engine_connection_diagnostics(normalized_url)
    db_engine = create_engine(normalized_url, **kwargs)

    if is_sqlite:
        @event.listens_for(db_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

    return db_engine


engine = _build_engine(settings.DATABASE_URL)

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
    class_=Session,
)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency providing a scoped SQLAlchemy database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
