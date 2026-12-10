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
    # Pool: Supabase session pooler cap 15 kết nối — giữ tổng ≤ 15
    # (5 + 5 = 10, chừa chỗ cho truy vấn trực tiếp/Deploy); pre-ping
    # bỏ kết nối chết do pooler đóng thay vì 500, recycle tránh
    # kết nối cũ. (Mặc định SQLAlchemy 5 + 10 = 15 đã cạn đúng
    # giới hạn khi 66 bài tải song song + N+1 giữ kết nối lâu.)
    pool_size=5,
    max_overflow=5,
    pool_pre_ping=True,
    pool_recycle=1800,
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
