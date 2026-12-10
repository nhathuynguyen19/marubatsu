"""Chống spam request cho endpoint auth — slowapi (trên thư viện `limits`).

Hai lớp chặn, bổ sung cho nhau:
- slowapi (lớp này): giới hạn theo IP — N lần / 15 phút, cửa sổ trượt
  (moving window, không bị dồn ở biên cửa sổ). Quá giới hạn thì 429
  {"code": "rate_limited"} + header Retry-After. Áp cho 3 endpoint auth
  nhạy cảm: đăng nhập, đăng ký, quên mật khẩu.
- LoginAttemptTracker trong AuthService (Đ14): khóa theo EMAIL sau 5 lần
  đăng nhập sai liên tiếp trong 15 phút (423 account_locked). Lớp này
  chặn theo email kể cả khi kẻ tấn công đổi IP.

Giới hạn ghi thẳng thành hằng số ở đây (không đọc từ settings): file
này KHÔNG được import app.config — test tích hợp Postgres đặt
DATABASE_URL trong fixture và yêu cầu settings chưa bị khởi tạo trước
đó, import config ở đây sẽ làm migration chạy sai DB.

Bộ nhớ đếm mặc định là memory:// — đủ cho 1 container uvicorn hiện
tại (mỗi worker giữ bộ nhớ riêng). Deploy nhiều worker thì đổi
storage_uri sang redis://... và thêm Redis vào docker-compose, vì bộ
nhớ của từng worker không chia sẻ cho nhau.

Key là IP thật của client (request.client.host) — KHÔNG tin header
X-Forwarded-For vì app đang chạy trực tiếp, không qua proxy tin cậy.
"""

from __future__ import annotations

from fastapi import Request
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from starlette.responses import JSONResponse

# Chặn 15 phút = 900 giây (header Retry-After báo cho client).
BLOCK_SECONDS = 15 * 60

# Số lần cho phép / 15 phút theo IP. Endpoint gửi mail đặt 3 lần cho
# chặt vì gửi mail thật tốn quota.
LOGIN_LIMIT = "5/15minutes"
REGISTER_LIMIT = "5/15minutes"
FORGOT_PASSWORD_LIMIT = "3/15minutes"


def _client_ip(request: Request) -> str:
    """IP client — bỏ qua X-Forwarded-For (xem ghi chú ở đầu file)."""
    return request.client.host if request.client else "unknown"


limiter = Limiter(
    key_func=_client_ip,
    storage_uri="memory://",
    strategy="moving-window",
)


async def rate_limit_exceeded_handler(
    request: Request, exc: RateLimitExceeded
) -> JSONResponse:
    """429 theo đúng định dạng lỗi của app: {"code", "message" tiếng Việt}."""
    return JSONResponse(
        status_code=429,
        content={
            "code": "rate_limited",
            "message": "Bạn gửi quá nhiều yêu cầu — thử lại sau 15 phút.",
        },
        headers={"Retry-After": str(BLOCK_SECONDS)},
    )
