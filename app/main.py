"""Marubatsu — API học từ vựng Marugoto A1 + A2.

Tầng Router (Phần 5): HTTP API trên nền Service (Phần 3 Business)
+ Repository (adapter). Router chỉ dịch HTTP ↔ service, không chứa
luật nghiệp vụ; lỗi business trả về {"code", "message" tiếng Việt}.
"""

from fastapi import FastAPI

from app.routers import auth, catalog, study, sync, words
from app.routers.deps import service_error_handler
from app.services.errors import ServiceError

app = FastAPI(title="Marubatsu")

app.add_exception_handler(ServiceError, service_error_handler)

app.include_router(auth.router)
app.include_router(catalog.router)
app.include_router(words.router)
app.include_router(study.router)
app.include_router(sync.router)


@app.get("/health")
async def health():
    return {"status": "ok"}
