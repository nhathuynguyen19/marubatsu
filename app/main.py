"""Marubatsu — API học từ vựng Marugoto A1 + A2.

Tầng Router (Phần 5): HTTP API trên nền Service (Phần 3 Business)
+ Repository (adapter). Router chỉ dịch HTTP ↔ service, không chứa
luật nghiệp vụ; lỗi business trả về {"code", "message" tiếng Việt}.
"""

import asyncio
import logging
import time
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware

# Log cua app (vd DevMailer ghi link xac minh/reset ra log de test lay)
# mac dinh root logger o WARNING nen INFO bi nuot — bat INFO de thay.
logging.basicConfig(level=logging.INFO)

from app.audit_context import AuditContextMiddleware
from app.config import settings
from app.db import AsyncSessionLocal
from app.abuse_trace import AbuseTraceMiddleware, save_alert_to_db
from app.payload_guard import PayloadGuardMiddleware
from app.rate_limit import (
    StaticExemptSlowAPIMiddleware,
    limiter,
    rate_limit_exceeded_handler,
)
from app.request_timing import RequestTimingMiddleware
from app.security_headers import SecurityHeadersMiddleware
from app.routers import (
    admin,
    announcements,
    auth,
    catalog,
    chatbot_prompt,
    feedback,
    foundations,
    manager,
    manager_alias,
    manager_role_alias,
    ranking,
    study,
    sync,
    words,
)
from app.routers.deps import (
    service_error_handler,
    http_error_handler,
    unhandled_error_handler,
    validation_error_handler,
)
from app.services.catalog_cache import (
    CatalogCache,
    run_preload_with_retries,
    run_revalidation_loop,
)
from app.services.errors import ServiceError
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text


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
app.add_middleware(StaticExemptSlowAPIMiddleware)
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
app.add_middleware(PayloadGuardMiddleware)
# Audit V32: context actor/request cho trigger db_audit_log
# (chỉ request ghi; xem app.audit_context).
app.add_middleware(AuditContextMiddleware)

# Truy vết tải dữ liệu bất thường (chống crawl 13/12: chỉ điều khoản +
# truy vết, không DRM/chặn thêm). Chỉ quan sát GET hàng loạt trong RAM,
# vượt ngưỡng mới ghi cảnh báo Admin ở task nền — không đệm/chậm response.
app.add_middleware(
    AbuseTraceMiddleware,
    secret=settings.secret_key,
    sink=save_alert_to_db,
)

app.add_exception_handler(ServiceError, service_error_handler)
from fastapi import HTTPException as _HTTPException

app.add_exception_handler(_HTTPException, http_error_handler)
app.add_exception_handler(Exception, unhandled_error_handler)
app.add_exception_handler(
    RequestValidationError, validation_error_handler
)

app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(announcements.router)
app.include_router(chatbot_prompt.router)
app.include_router(catalog.router)
app.include_router(words.router)
app.include_router(study.router)
app.include_router(sync.router)
app.include_router(feedback.router)
app.include_router(ranking.router)
app.include_router(foundations.router)
app.include_router(manager.router)
app.include_router(manager_alias.router)
app.include_router(manager_role_alias.router)
from app.seo import create_seo_router

app.include_router(create_seo_router())


# Cache kết quả kiểm tra DB cho /health: Koyeb health check + cron
# keepalive gọi thường xuyên, không query DB mỗi lần (pool chỉ
# 5+5 kết nối, mỗi checkout tốn vòng Frankfurt-Singapore). TTL 15s
# đủ tươi để Deploy biết DB sập, đủ thưa để không tốn pool.
_db_health_cache = {"timestamp": 0.0, "status": "unavailable"}
_DB_HEALTH_CACHE_TTL = 15.0


async def _check_db(session_factory, timeout=5.0) -> str:
    """Ping DB (SELECT 1) có timeout, cache 15s: "ok"/"unavailable"."""
    if time.monotonic() - _db_health_cache["timestamp"] < _DB_HEALTH_CACHE_TTL:
        return _db_health_cache["status"]

    async def _ping():
        async with session_factory() as session:
            await session.execute(text("SELECT 1"))

    try:
        await asyncio.wait_for(_ping(), timeout=timeout)
        status = "ok"
    except Exception:
        status = "unavailable"
    _db_health_cache["timestamp"] = time.monotonic()
    _db_health_cache["status"] = status
    return status


@app.get("/health")
async def health():
    # /health KHÔNG chờ preload (§5.2 — Koyeb health check phải trả
    # ngay) và được miễn rate limit (StaticExemptSlowAPIMiddleware).
    # Luôn trả 200 khi app còn sống: DB/cache sập thì báo trong body
    # ("db"/"catalog_cache": "unavailable") để Deploy biết — trả 503
    # làm Koyeb restart app cũng không cứu được DB ngoài.
    body = {"status": "ok", "db": await _check_db(AsyncSessionLocal)}
    if app.state.catalog_cache.status == "unavailable":
        body["catalog_cache"] = "unavailable"
    return body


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
