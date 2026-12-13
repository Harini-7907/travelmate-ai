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


def test_build_engine_logs_safe_supabase_pooler_boolean_diagnostics_without_secrets(caplog) -> None:
    secret_password = "SuperSecretPassword98765"
    expected_username = "postgres.docfvzonlwayuyprudlb"
    pooler_url = (
        f"postgresql://{expected_username}:{secret_password}"
        "@aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    with caplog.at_level("WARNING", logger="app.database.session"):
        eng = _build_engine(pooler_url)
    try:
        assert any(
            "driver=postgresql+psycopg" in rec.message
            and "parsed_username_is_postgres=False" in rec.message
            and "parsed_username_has_project_ref=True" in rec.message
            and "parsed_username_matches_expected_project_ref=True" in rec.message
            and "parsed_host_matches_expected_pooler=True" in rec.message
            for rec in caplog.records
        )
        for rec in caplog.records:
            assert secret_password not in rec.message
            assert expected_username not in rec.message
            assert "docfvzonlwayuyprudlb" not in rec.message
            assert "aws-0-ap-south-1.pooler.supabase.com" not in rec.message
            assert "postgresql://" not in rec.message
            assert "postgresql+psycopg://" not in rec.message
    finally:
        eng.dispose()


def test_build_engine_logs_safe_plain_postgres_other_ref_and_sqlite_booleans(caplog) -> None:
    secret_password = "AnotherSecretPassword12345"
    plain_postgres_pooler_url = (
        f"postgresql://postgres:{secret_password}"
        "@aws-0-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require"
    )
    other_ref_username = "postgres.otherprojectref0000"
    other_ref_url = f"postgresql://{other_ref_username}:{secret_password}@localhost:5432/travelmate_ai"

    with caplog.at_level("WARNING", logger="app.database.session"):
        eng_plain = _build_engine(plain_postgres_pooler_url)
        eng_other = _build_engine(other_ref_url)
        eng_sqlite = _build_engine("sqlite:///:memory:")
    try:
        assert any(
            "driver=postgresql+psycopg" in rec.message
            and "parsed_username_is_postgres=True" in rec.message
            and "parsed_username_has_project_ref=False" in rec.message
            and "parsed_username_matches_expected_project_ref=False" in rec.message
            and "parsed_host_matches_expected_pooler=True" in rec.message
            for rec in caplog.records
        )
        assert any(
            "driver=postgresql+psycopg" in rec.message
            and "parsed_username_is_postgres=False" in rec.message
            and "parsed_username_has_project_ref=True" in rec.message
            and "parsed_username_matches_expected_project_ref=False" in rec.message
            and "parsed_host_matches_expected_pooler=False" in rec.message
            for rec in caplog.records
        )
        assert any(
            "driver=sqlite" in rec.message
            and "parsed_username_is_postgres=False" in rec.message
            and "parsed_username_has_project_ref=False" in rec.message
            and "parsed_username_matches_expected_project_ref=False" in rec.message
            and "parsed_host_matches_expected_pooler=False" in rec.message
            for rec in caplog.records
        )
        for rec in caplog.records:
            assert secret_password not in rec.message
            assert other_ref_username not in rec.message
            assert "otherprojectref0000" not in rec.message
            assert "postgresql://" not in rec.message
    finally:
        eng_plain.dispose()
        eng_other.dispose()
        eng_sqlite.dispose()
