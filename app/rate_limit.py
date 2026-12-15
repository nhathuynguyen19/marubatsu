"""Chống spam request cho endpoint auth — slowapi (trên thư viện `limits`).

Hai lớp chặn, bổ sung cho nhau:
- slowapi (lớp này): giới hạn chung 50 request/phút/IP cho endpoint
  API (default_limits) — MIỄN trừ static/health: GET/HEAD trang, tài
  sản tĩnh, /__version, /__manifest và /health không tính vào giới
  hạn chung (StaticExemptSlowAPIMiddleware, kiểm tra theo path vì
  catch-all frontend đăng ký cuối làm exempt theo handler của slowapi
  sẽ miễn mọi GET kể cả API). Giới hạn riêng chặt hơn cho 4 endpoint
  auth nhạy cảm (đăng nhập, đăng ký, quên mật khẩu, gửi lại xác minh)
  — N lần / 15 phút, cửa sổ trượt (moving window, không bị dồn ở biên
  cửa sổ). Quá giới hạn thì 429 {"code": ErrorCode.RATE_LIMITED} + header
  Retry-After.
- Giới hạn riêng cho 2 endpoint nặng — 10 lần / phút: `/catalog/full`
  theo IP (`CATALOG_FULL_LIMIT`), `/sync/full` theo user
  (`SYNC_FULL_LIMIT`, key là user ID từ JWT — xem `_sync_user_key`).
  Mỗi lần tải ~1,2MB + nhiều query DB, dội vào sẽ cạn pool (tối đa
  10 kết nối); dùng thường chỉ ~1 lần mỗi lần cold load, vài lần/giờ.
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

from app.constants import ErrorCode

import base64
import json

from fastapi import Request
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from starlette.responses import JSONResponse

from app.frontend import API_PREFIXES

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
# Tự xóa tài khoản: 3 lần / 15 phút (audit pháp lý, mục 2) — thao
# tác phá hủy, không cho thử mật khẩu dồn dập.
DELETE_ACCOUNT_LIMIT = "3/15minutes"
# Audit API spam đợt 2: dò token đặt lại mật khẩu theo IP (token
# 32 byte nên chủ yếu chặn spam DB/bcrypt; dùng thật hiếm, NAT
# lớp học vẫn đủ 10 lần/15 phút).
RESET_PASSWORD_LIMIT = "10/15minutes"
# Audit API spam đợt 4: avatar mỗi lần PUT tới 2MB lên R2 + liệt
# kê/xóa object cũ — trần 10/giờ theo user (key _sync_user_key,
# đổi IP không né, NAT lớp học không khóa oan user khác).
AVATAR_LIMIT = "10/hour"

# Giới hạn riêng cho endpoint nặng — 10 lần / phút (Giám đốc Backend
# duyệt 11/12, việc (3) chống phá trang). Mỗi lần tải full ~1,2MB +
# nhiều query DB nên dội vào sẽ cạn pool (tối đa 10 kết nối); dùng
# thường chỉ ~1 lần mỗi lần cold load, vài lần/giờ.
# - /catalog/full (public, guest): theo IP.
# - /sync/full (cần đăng nhập): theo user ID từ JWT (xem
#   _sync_user_key) — 1 user spam không khóa user khác chung IP/NAT.
CATALOG_FULL_LIMIT = "10/minute"
SYNC_FULL_LIMIT = "10/minute"
# Audit API spam đợt 5: delta since=epoch trả gần toàn bộ Kho nên
# cùng trần nặng như full (catalog theo IP, sync theo user), không
# vòng qua bằng mốc cũ; delta thật chỉ gọi khi version đổi.
CATALOG_DELTA_LIMIT = "10/minute"
SYNC_DELTA_LIMIT = "10/minute"
# Audit API spam đợt 6: cache/reload tải lại toàn bộ RAM cache từ
# DB + audit mỗi lần — trần 5/phút theo Admin (key _sync_user_key),
# dùng thật chỉ sau seed/migration/sửa SQL tay.
CACHE_RELOAD_LIMIT = "5/minute"
# Audit API spam đợt 7: ghi Kho trực tiếp (foundations/grammar/
# words) mỗi lần kèm audit + tái kiểm cache + edited_at đẩy delta
# cho mọi client — trần 120/giờ theo Admin (key _sync_user_key,
# đổi IP không né, Admin khác không khóa oan); sửa tay thật
# ~1 lần/30 giây sustained vẫn đủ. Đường nặng quét quan hệ
# (convert-matching/remove-origin/hard-delete/impact) 30/giờ.
KHO_WRITE_LIMIT = "120/hour"
KHO_HEAVY_LIMIT = "30/hour"


def _client_ip(request: Request) -> str:
    """IP client — request.client.host đã là IP thật nhờ uvicorn proxy headers."""
    return request.client.host if request.client else "unknown"


def _sync_user_key(request: Request) -> str:
    """Key giới hạn cho /sync/full: theo user ID từ JWT, fallback về IP.

    Đọc `sub` từ payload JWT (base64-decode, KHÔNG xác minh chữ ký) —
    an toàn vì `get_current_user` (dependency của route /sync/full) đã
    xác minh JWT trước khi slowapi kiểm tra giới hạn: FastAPI resolve
    dependency trước khi gọi hàm endpoint đã wrap bởi slowapi, nên nếu
    JWT không hợp lệ thì route đã trả 401 và hàm này không bao giờ
    chạy. Khi hàm này chạy thì JWT đã được xác minh rồi — đọc `sub`
    không cần xác minh lại.

    `sub` là user ID dạng UUID (xem `create_access_token` trong
    app/services/auth.py: `"sub": str(user_id)`). Trả `user:<id>` để
    key phân biệt rõ với key IP. Không lấy được user ID (không có
    header, token sai dạng, payload không decode được, không có `sub`)
    thì fallback về IP qua `_client_ip`. Hàm luôn trả 1 chuỗi hợp lệ,
    không raise.
    """
    auth = request.headers.get("authorization", "")
    if auth.startswith("Bearer "):
        token = auth[7:].strip()
        parts = token.split(".")
        if len(parts) == 3:
            try:
                payload_b64 = parts[1]
                payload_b64 += "=" * (-len(payload_b64) % 4)
                payload = json.loads(base64.urlsafe_b64decode(payload_b64))
                sub = payload.get("sub")
                if sub:
                    return f"user:{sub}"
            except Exception:
                pass
    return _client_ip(request)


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
    elif retry_after == 900:
        wait_text = "15 phút"
    else:
        wait_text = f"{retry_after // 60} phút"
    return JSONResponse(
        status_code=429,
        content={
            "code": ErrorCode.RATE_LIMITED,
            "message": f"Bạn gửi quá nhiều yêu cầu — thử lại sau {wait_text}.",
        },
        headers={"Retry-After": str(retry_after)},
    )


class StaticExemptSlowAPIMiddleware(SlowAPIMiddleware):
    """SlowAPIMiddleware miễn giới hạn chung cho static + /health.

    Kiểm tra theo path, không dùng @limiter.exempt theo handler: route
    catch-all GET /{path:path} của frontend đăng ký cuối cùng nên
    slowapi luôn resolve handler là catch-all cho mọi GET — exempt
    handler đó sẽ miễn luôn cả API GET. Ở đây chỉ miễn GET/HEAD mà
    path không thuộc tiền tố API (trang, tài sản tĩnh, /__version,
    /__manifest, 404.html) và /health. API GET/POST vẫn qua giới hạn
    chung 50/phút/IP như cũ; giới hạn riêng từng route (decorator)
    không đổi.
    """

    async def dispatch(self, request, call_next):
        path = request.url.path
        if request.method in ("GET", "HEAD") and (
            path == "/health"
            or not path.lstrip("/").startswith(API_PREFIXES)
        ):
            return await call_next(request)
        return await super().dispatch(request, call_next)
