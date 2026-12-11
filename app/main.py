"""Marubatsu — API học từ vựng Marugoto A1 + A2.

Tầng Router (Phần 5): HTTP API trên nền Service (Phần 3 Business)
+ Repository (adapter). Router chỉ dịch HTTP ↔ service, không chứa
luật nghiệp vụ; lỗi business trả về {"code", "message" tiếng Việt}.
"""

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware

# Log cua app (vd DevMailer ghi link xac minh/reset ra log de test lay)
# mac dinh root logger o WARNING nen INFO bi nuot — bat INFO de thay.
logging.basicConfig(level=logging.INFO)

from app.config import settings
from app.db import AsyncSessionLocal
from app.rate_limit import limiter, rate_limit_exceeded_handler
from app.request_timing import RequestTimingMiddleware
from app.security_headers import SecurityHeadersMiddleware
from app.routers import (
    admin,
    auth,
    catalog,
    feedback,
    foundations,
    ranking,
    study,
    sync,
    words,
)
from app.routers.deps import service_error_handler
from app.services.catalog_cache import (
    CatalogCache,
    run_preload_with_retries,
    run_revalidation_loop,
)
from app.services.errors import ServiceError
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware


def create_lifespan(session_factory):
    """Lifespan khởi động cache server (kế hoạch §5.2, bước 1 + §5.3C
    bước 3).

    Preload chạy NỀN (background task) — bước 1 chưa có endpoint nào
    đọc cache nên app khởi động ngay, không chặn vì preload; task
    nền tái kiểm tra 60s (bước 3) chạy song song; tắt app thì hủy cả
    2 task. Tách thành factory để test dùng session factory giả mà
    vẫn chạy đúng code lifespan thật.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        cache = app.state.catalog_cache
        preload_task = asyncio.create_task(
            run_preload_with_retries(cache, session_factory)
        )
        # Bước 3 (§5.3C): task nền tái kiểm tra 60s — ngủ 60s trước
        # lần kiểm tra đầu (preload vừa xong đã đặt mốc), DB lỗi thì
        # log rồi thử lại chu kỳ sau (không chết task).
        revalidate_task = asyncio.create_task(
            run_revalidation_loop(cache, session_factory)
        )
        try:
            yield
        finally:
            revalidate_task.cancel()
            preload_task.cancel()
            with suppress(asyncio.CancelledError):
                await revalidate_task
            with suppress(asyncio.CancelledError):
                await preload_task

    return lifespan


# /docs, /redoc, /openapi.json chi mo o dev: schema API day du khong
# phuc vu cong khai tren production (ra lo thong tin 11/12). Dockerfile
# dat APP_ENV=prod; local dev giu nguyen de xem API.
_is_dev = settings.app_env == "dev"
app = FastAPI(
    title="Marubatsu",
    lifespan=create_lifespan(AsyncSessionLocal),
    docs_url="/docs" if _is_dev else None,
    redoc_url="/redoc" if _is_dev else None,
    openapi_url="/openapi.json" if _is_dev else None,
)

# Nén gzip (giải pháp 1 — Slim A + nén): chỉ nén response ≥ 1 KB,
# mức 6. Starlette có sẵn, không thêm dependency. Cloudflare đã nén
# Brotli trên live nên nén ở app là bảo hiểm cho traffic thẳng vào
# app (VM, localhost, Koyeb origin bypass Cloudflare); lợi ích
# production ≈ 0 nhưng không hại. Không rút ngắn tên key (quyết định
# của Giám đốc Backend — sau gzip chỉ thêm ~10–20 KB, breaking change).
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)

# RAM cache dữ liệu chung (bước 1 kế hoạch cache server) — tạo sẵn ở
# đây (chưa chạm DB), lifespan chỉ chạy preload vào nó.
app.state.catalog_cache = CatalogCache()

# Chống spam request (slowapi): giới hạn theo IP cho mọi endpoint
# (middleware — không có nó thì default_limits 50/phút không chạy,
# decorator @limiter.limit chỉ kiểm tra giới hạn riêng từng route).
app.state.limiter = limiter
app.add_middleware(SlowAPIMiddleware)
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

# CORS local-dev TẠM (2026-12-10, để thử tính năng viết): trang frontend
# tĩnh chạy ở :3000 gọi API :8000, kể cả khi chạy trên laptop sau này.
# Chỉ cho origin local, không mở public.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://192.168.1.61:3000",
        "http://100.71.127.107:3000",
    ],
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)

# Log timing request (Giám đốc Backend duyệt 11/12): thêm CUỐI CÙNG để
# nằm ngoài cùng (Starlette: middleware thêm sau chạy trước), đo cả
# thời gian qua CORS/rate-limit/gzip và ghi cả request bị chặn 429.
# Chỉ method/path/status/duration_ms, không query/header/body/token.
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestTimingMiddleware)

app.add_exception_handler(ServiceError, service_error_handler)

app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(catalog.router)
app.include_router(words.router)
app.include_router(study.router)
app.include_router(sync.router)
app.include_router(feedback.router)
app.include_router(ranking.router)
app.include_router(foundations.router)


@app.get("/health")
async def health():
    # /health KHÔNG chờ preload (§5.2 — Koyeb health check phải trả
    # ngay). Chỉ báo thêm khi preload thất bại hẳn để Deploy biết.
    cache = app.state.catalog_cache
    if cache.status == "unavailable":
        return {"status": "ok", "catalog_cache": "unavailable"}
    return {"status": "ok"}


# Frontend tinh gop chung service (Koyeb 1 service, anh chot 14:46):
# FastAPI phuc vu luon trang + tep tinh nhu serve.py. Dang ky CUOI CUNG,
# sau moi route API (ke ca /health o tren) — vi router frontend co
# catch-all GET /{path:path} se chan bat cu route GET nao dang ky sau no
# (vd /health ma dang ky sau se bi catch-all tra 404). Khong co thu muc
# frontend thi API chay mot minh.
from app.frontend import create_frontend_router, get_frontend_root

_frontend_root = get_frontend_root()
if _frontend_root is not None:
    app.include_router(create_frontend_router(_frontend_root))
else:
    logging.getLogger(__name__).warning(
        "khong thay thu muc frontend — chi phuc vu API"
    )
