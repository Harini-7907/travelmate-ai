from alembic.config import Config
from sqlalchemy import text

from app.database.session import _build_engine, normalize_database_url


def test_normalize_postgresql_scheme_to_psycopg() -> None:
    neon_url = "postgresql://neondb_owner:secret@ep-example.us-east-2.aws.neon.tech/neondb?sslmode=require"
    assert normalize_database_url(neon_url) == (
        "postgresql+psycopg://neondb_owner:secret@ep-example.us-east-2.aws.neon.tech/neondb?sslmode=require"
    )


def test_normalize_legacy_postgres_scheme_to_psycopg() -> None:
    legacy_url = "postgres://user:pass@db.example.com:5432/travelmate?sslmode=require"
    assert normalize_database_url(legacy_url) == (
        "postgresql+psycopg://user:pass@db.example.com:5432/travelmate?sslmode=require"
    )


def test_preserve_explicit_postgres_drivers() -> None:
    psycopg_url = "postgresql+psycopg://user:pass@localhost:5432/travelmate_ai"
    pg8000_url = "postgresql+pg8000://postgres@localhost:5432/travelmate_ai"
    assert normalize_database_url(psycopg_url) == psycopg_url
    assert normalize_database_url(pg8000_url) == pg8000_url


def test_preserve_sqlite_urls_unchanged() -> None:
    sqlite_urls = [
        "sqlite:///./travelmate_dev.db",
        "sqlite:///:memory:",
        "sqlite:///file:/tmp/example.sqlite3?mode=ro&uri=true",
    ]
    for url in sqlite_urls:
        assert normalize_database_url(url) == url


def test_build_engine_uses_psycopg_for_neon_url() -> None:
    neon_url = "postgresql://neondb_owner:placeholder@ep-example.neon.tech/neondb?sslmode=require"
    eng = _build_engine(neon_url)
    try:
        assert eng.url.drivername == "postgresql+psycopg"
        assert eng.pool._pre_ping is True
    finally:
        eng.dispose()


def test_build_engine_preserves_sqlite_foreign_keys() -> None:
    eng = _build_engine("sqlite:///:memory:")
    try:
        assert eng.url.drivername == "sqlite"
        with eng.connect() as conn:
            fk_enabled = conn.execute(text("PRAGMA foreign_keys")).scalar()
            assert fk_enabled == 1
    finally:
        eng.dispose()


def test_alembic_config_url_escaping_and_normalization() -> None:
    cfg = Config()
    raw_url = "postgresql://user:p%40ss@ep-example.neon.tech/neondb?sslmode=require"
    normalized = normalize_database_url(raw_url)
    cfg.set_main_option("sqlalchemy.url", normalized.replace("%", "%%"))
    assert cfg.get_main_option("sqlalchemy.url") == (
        "postgresql+psycopg://user:p%40ss@ep-example.neon.tech/neondb?sslmode=require"
    )
