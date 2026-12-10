"""CAPTCHA miễn phí — ALTCHA (proof-of-work, tự host, không tài khoản).

Chọn ALTCHA vì: miễn phí hoàn toàn, không cần tạo tài khoản ở đâu,
không khóa API của bên thứ ba, không hiện câu đố làm phiền người dùng
— trình duyệt tự giải bài toán proof-of-work trong nền (thường < 1
giây) rồi gửi kèm khi đăng ký/đăng nhập. Thư viện server chính thức
`altcha` (PyPI) làm đúng giao thức v2 nên widget chính thức tương
thích — không tự viết lại thuật toán.

Các lựa chọn khác đã cân nhắc (không chọn):
- Cloudflare Turnstile / Google reCAPTCHA / hCaptcha: miễn phí ở
  mức dùng này nhưng đều cần tạo tài khoản + lấy key, lại thêm bên
  thứ ba; Turnstile còn là Cloudflare (trang này đã quyết không dùng
  Cloudflare).
- Tự vẽ câu đố toán/chữ: miễn phí nhưng bot giải được trong 1 nốt
  nhạc, không gọi là CAPTCHA được.

Cách hoạt động:
- `GET /auth/captcha-challenge` trả thử thách (JSON đúng định dạng
  widget cần): trình duyệt giải proof-of-work PBKDF2 (cost 5000),
  được chuỗi payload base64, gửi kèm trong `captcha` của request
  đăng ký/đăng nhập; server kiểm tra chữ ký HMAC + lời giải + hạn
  10 phút + chống dùng lại (mỗi salt chỉ chấp nhận 1 lần — thư viện
  không tự đốt thử thách nên mình tự ghi lại).
- Khóa HMAC suy ra từ SECRET_KEY (không thêm biến môi trường mới).

Gắn widget ở form đăng nhập/đăng ký (việc của bên Code UI khi làm
form — backend đã sẵn):
    <script async defer src="https://cdn.jsdelivr.net/gh/altcha-org/altcha/dist/main/altcha.min.js" type="module"></script>
    <altcha-widget challenge="http://localhost:8000/auth/captcha-challenge"></altcha-widget>
  Widget tự lấy thử thách, tự giải, tự nhét payload base64 vào field
  ẩn `altcha`; frontend đọc `document.querySelector('altcha-widget').value`
  rồi gửi làm `captcha` trong JSON. Lưu ý: widget cần secure context
  (HTTPS hoặc localhost) vì dùng WebCrypto — mở trang qua IP LAN
  (http://192.168.x.x:3000) trên điện thoại thì widget có thể không
  chạy; lúc đó test đăng nhập trên laptop qua localhost.

Test bằng curl (không có form): lấy thử thách rồi giải bằng Python:
    python3 -c "from altcha import *; ..."  (xem tests/test_captcha.py)

File này KHÔNG import app.config (xem ghi chú ở rate_limit.py về
bẫy đóng băng settings trong test tích hợp) — secret được truyền vào
từ deps.py.
"""

from __future__ import annotations

import hashlib
import hmac
import time

from altcha import (
    Payload,
    create_challenge,
    derive_key_pbkdf2,
    verify_solution,
)

ALGORITHM = "PBKDF2/SHA-256"
COST = 5000
CHALLENGE_TTL_SECONDS = 600  # thử thách hết hạn sau 10 phút


def derive_captcha_key(secret_key: str) -> str:
    """Khóa HMAC riêng cho CAPTCHA, suy ra từ SECRET_KEY."""
    return hmac.new(
        secret_key.encode("utf-8"), b"altcha-captcha", hashlib.sha256
    ).hexdigest()


class AltchaCaptcha:
    """Phát thử thách + kiểm tra lời giải ALTCHA (giao thức v2)."""

    def __init__(self, hmac_secret: str) -> None:
        self.hmac_secret = hmac_secret
        self._used: dict[str, int] = {}  # salt -> hết hạn (unix)

    def create_challenge(self) -> dict:
        """Thử thách mới, đúng JSON widget cần."""
        challenge = create_challenge(
            algorithm=ALGORITHM,
            cost=COST,
            derive_key=derive_key_pbkdf2,
            hmac_secret=self.hmac_secret,
            expires_at=int(time.time()) + CHALLENGE_TTL_SECONDS,
        )
        return challenge.to_dict()

    def verify(self, payload_b64: str) -> bool:
        """Kiểm tra payload base64 widget gửi kèm: chữ ký + lời giải +
        chưa hết hạn + chưa dùng rồi. Sai bất cứ gì cũng False."""
        try:
            payload = Payload.from_base64(payload_b64)
        except Exception:
            return False
        params = payload.challenge.parameters
        salt = params.salt
        self._prune()
        if salt in self._used:
            return False
        result = verify_solution(
            payload_b64, self.hmac_secret, derive_key=derive_key_pbkdf2
        )
        if not result.verified:
            return False
        self._used[salt] = params.expires_at
        return True

    def _prune(self) -> None:
        now = int(time.time())
        expired = [salt for salt, exp in self._used.items() if exp < now]
        for salt in expired:
            del self._used[salt]
