"""Chống spam request cho endpoint auth — slowapi (trên thư viện `limits`).

Hai lớp chặn, bổ sung cho nhau:
- slowapi (lớp này): giới hạn chung 50 request/phút/IP cho MỌI
  endpoint (default_limits) + giới hạn riêng chặt hơn cho 3 endpoint
  auth nhạy cảm (đăng nhập, đăng ký, quên mật khẩu) — N lần / 15
  phút, cửa sổ trượt (moving window, không bị dồn ở biên cửa sổ).
  Quá giới hạn thì 429 {"code": "rate_limited"} + header Retry-After.
- LoginAttemptTracker trong AuthService (Đ14): khóa theo EMAIL sau 5 lần
  đăng nhập sai liên tiếp trong 15 phút (423 account_locked). Lớp này
  chặn theo email kể cả khi kẻ tấn công đổi IP.

Chưa làm theo quyết định của anh (10/12): chặn IP (ban IP) — khoan
đã, chỉ giới hạn + CAPTCHA trước.

Giới hạn ghi thẳng thành hằng số ở đây (không đọc từ settings): file
này KHÔNG được import app.config — test tích hợp Postgres đặt
DATABASE_URL trong fixture và yêu cầu settings chưa bị khởi tạo trước
đó, import config ở đây sẽ làm migration chạy sai DB.

Bộ nhớ đếm mặc định là memory:// — đủ cho 1 container uvicorn hiện
tại (mỗi worker giữ bộ nhớ riêng). Deploy nhiều worker thì đổi
storage_uri sang redis://... và thêm Redis vào docker-compose, vì bộ
nhớ của từng worker không chia sẻ cho nhau.

Key là IP thật của client (request.client.host) — uvicorn --proxy-headers
+ --forwarded-allow-ips tin cậy proxy Koyeb, đặt request.client.host =
IP thật từ X-Forwarded-For (xem Dockerfile).
"""

from __future__ import annotations

from fastapi import Request
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from starlette.responses import JSONResponse

# Giới hạn chung: 50 request/phút/IP cho mọi endpoint (anh chốt 10/12).
# Giới hạn riêng cho endpoint auth (chặt hơn) ở dưới; request phải qua
# cả hai lớp.
GLOBAL_LIMIT = "50/minute"

# Chặn 15 phút = 900 giây (header Retry-After báo cho client).
BLOCK_SECONDS = 15 * 60

# Số lần cho phép / 15 phút theo IP. Endpoint gửi mail đặt 3 lần cho
# chặt vì gửi mail thật tốn quota.
LOGIN_LIMIT = "5/15minutes"
REGISTER_LIMIT = "5/15minutes"
FORGOT_PASSWORD_LIMIT = "3/15minutes"
RESEND_VERIFICATION_LIMIT = "3/15minutes"


def _client_ip(request: Request) -> str:
    """IP client — request.client.host đã là IP thật nhờ uvicorn proxy headers."""
    return request.client.host if request.client else "unknown"


limiter = Limiter(
    key_func=_client_ip,
    default_limits=[GLOBAL_LIMIT],
    storage_uri="memory://",
    strategy="moving-window",
)


def rate_limit_exceeded_handler(
    request: Request, exc: RateLimitExceeded
) -> JSONResponse:
    """429 theo đúng định dạng lỗi của app: {"code", "message" tiếng Việt}.

    PHẢI là hàm thường (không async): SlowAPIMiddleware gọi handler qua
    đường đồng bộ và sẽ thay handler async bằng handler mặc định của
    slowapi (trả {"error": ...} thay vì {"code", "message"}).

    Thời gian chờ lấy từ giới hạn vừa chạm (giới hạn chung 50/phút thì
    60 giây, giới hạn riêng auth thì 900 giây) để Retry-After và câu
    thông báo khớp nhau.
    """
    retry_after = BLOCK_SECONDS
    # exc.limit là wrapper Limit của slowapi — RateLimitItem thật nằm
    # ở .limit bên trong, mới có get_expiry() (số giây của cửa sổ).
    limit = getattr(exc, "limit", None)
    item = getattr(limit, "limit", limit)
    get_expiry = getattr(item, "get_expiry", None)
    if callable(get_expiry):
        try:
            retry_after = int(get_expiry())
        except Exception:
            pass
    if retry_after <= 60:
        wait_text = "1 phút"
    elif retry_after < 900:
        wait_text = f"{retry_after // 60} phút"
    else:
        wait_text = "15 phút"
    return JSONResponse(
        status_code=429,
        content={
            "code": "rate_limited",
            "message": f"Bạn gửi quá nhiều yêu cầu — thử lại sau {wait_text}.",
        },
        headers={"Retry-After": str(retry_after)},
    )
