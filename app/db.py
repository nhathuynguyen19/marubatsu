"""Kết nối DB — SQLAlchemy 2.0 async + asyncpg (PostgreSQL)."""

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from .config import settings

engine = create_async_engine(
    settings.database_url,
    echo=settings.app_env == "dev",
    # Tham số kết nối thêm (settings.database_connect_args):
    # SSL "require" khi DB là Supabase + statement_cache_size=0
    # (tắt cache prepared statement cho PgBouncer pooler 6543).
    # asyncpg không đọc ?sslmode= trong URL nên phải truyền ở đây.
    connect_args=settings.database_connect_args,
)

AsyncSessionLocal = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


async def get_session():
    """Dependency cho FastAPI — mở session theo request rồi đóng."""
    async with AsyncSessionLocal() as session:
        yield session
