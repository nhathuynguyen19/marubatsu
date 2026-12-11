"""Marubatsu — API học từ vựng Marugoto A1 + A2.

Tầng Router (Phần 5): HTTP API trên nền Service (Phần 3 Business)
+ Repository (adapter). Router chỉ dịch HTTP ↔ service, không chứa
luật nghiệp vụ; lỗi business trả về {"code", "message" tiếng Việt}.
"""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Log cua app (vd DevMailer ghi link xac minh/reset ra log de test lay)
# mac dinh root logger o WARNING nen INFO bi nuot — bat INFO de thay.
logging.basicConfig(level=logging.INFO)

from app.rate_limit import limiter, rate_limit_exceeded_handler
from app.routers import auth, catalog, feedback, foundations, study, sync, words
from app.routers.deps import service_error_handler
from app.services.errors import ServiceError
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

app = FastAPI(title="Marubatsu")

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

app.add_exception_handler(ServiceError, service_error_handler)

app.include_router(auth.router)
app.include_router(catalog.router)
app.include_router(words.router)
app.include_router(study.router)
app.include_router(sync.router)
app.include_router(feedback.router)
app.include_router(foundations.router)


@app.get("/health")
async def health():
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
