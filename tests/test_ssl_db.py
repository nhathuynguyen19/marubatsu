"""Test SSL cho Supabase + tat cache prepared statement cho pooler.

Chi kiem Settings.database_connect_args (cho dung chung giua
app/db.py va alembic/env.py). Khong can DB that.

QUAN TRONG (bai hoc su co 12:44): KHONG import app.config o cap
module — pytest nap moi file test luc thu thap (collection), truoc
khi fixture tich hop dat DATABASE_URL tam; import som lam `settings`
dong bang URL DB live (.env) roi fixture chay `alembic upgrade head`
nham sang DB live, 10 test tich hop rot het. Vi vay import Settings
trong ham test (luc chay, sau tich hop) — file nay cung dat ten de
xep sau test_integration_postgres.py theo abc.
"""

from __future__ import annotations


def _settings(database_url: str):
    from app.config import Settings

    return Settings(database_url=database_url)


def test_local_db_no_ssl():
    s = _settings(
        "postgresql+asyncpg://marubatsu:marubatsu"
        "@127.0.0.1:5432/marubatsu"
    )
    assert s.database_connect_args == {"statement_cache_size": 0}


def test_supabase_pooler_ssl():
    s = _settings(
        "postgresql+asyncpg://postgres.xxx:pass"
        "@aws-0-ap-southeast-1.pooler.supabase.com:6543/postgres"
    )
    assert s.database_connect_args == {
        "ssl": "require",
        "statement_cache_size": 0,
    }


def test_supabase_direct_ssl():
    s = _settings(
        "postgresql+asyncpg://postgres:pass"
        "@db.xxx.supabase.co:5432/postgres"
    )
    assert s.database_connect_args == {
        "ssl": "require",
        "statement_cache_size": 0,
    }


def test_statement_cache_disabled_on_engine():
    """Engine that duoc voi connect_args cua Settings (ca URL Supabase
    lan URL local) — dialect asyncpg chap nhan tham so
    statement_cache_size (che do chong PgBouncer transaction pooler).
    Gia tri 0 da duoc kiem o 3 test tren (nguon duy nhat la
    Settings.database_connect_args, ca app/db.py lan alembic/env.py
    deu doc tu do)."""
    from sqlalchemy.ext.asyncio import create_async_engine

    for url in (
        "postgresql+asyncpg://postgres:pass@db.xxx.supabase.co:5432/postgres",
        "postgresql+asyncpg://marubatsu:marubatsu@127.0.0.1:5432/marubatsu",
    ):
        s = _settings(url)
        engine = create_async_engine(
            s.database_url, connect_args=s.database_connect_args
        )
        assert engine.dialect.driver == "asyncpg"
        assert s.database_connect_args["statement_cache_size"] == 0


# -- Chuan hoa scheme postgresql:// -> postgresql+asyncpg:// (Koyeb 14:37:
# DATABASE_URL dang postgresql:// lam SQLAlchemy hieu driver psycopg,
# app crash ModuleNotFoundError: No module named 'psycopg'). --------


def test_bare_postgresql_scheme_normalized():
    s = _settings("postgresql://postgres:pass@db.xxx.supabase.co:5432/postgres")
    assert s.database_url == (
        "postgresql+asyncpg://postgres:pass@db.xxx.supabase.co:5432/postgres"
    )


def test_asyncpg_scheme_unchanged():
    url = "postgresql+asyncpg://marubatsu:marubatsu@127.0.0.1:5432/marubatsu"
    assert _settings(url).database_url == url


def test_other_scheme_unchanged():
    url = "sqlite+aiosqlite:///tmp/test.db"
    assert _settings(url).database_url == url


def test_normalized_url_builds_asyncpg_engine():
    """URL dang postgresql:// sau chuan hoa tao duoc engine asyncpg
    (khong can noi that — chi kiem driver duoc chon dung)."""
    from sqlalchemy.ext.asyncio import create_async_engine

    s = _settings("postgresql://postgres:pass@db.xxx.supabase.co:5432/postgres")
    engine = create_async_engine(s.database_url)
    assert engine.dialect.driver == "asyncpg"
