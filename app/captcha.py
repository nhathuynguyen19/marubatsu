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
- `GET /auth/captcha-challenge` trả thử thách v2 (JSON đúng định dạng
  widget cần): trình duyệt giải proof-of-work PBKDF2 (cost 5000),
  được chuỗi payload base64, gửi kèm trong `captcha` của request
  đăng ký/đăng nhập; server kiểm tra chữ ký HMAC + lời giải + hạn
  10 phút + chống dùng lại (mỗi salt chỉ chấp nhận 1 lần — thư viện
  không tự đốt thử thách nên mình tự ghi lại).
- `GET /auth/captcha-challenge-v1` trả thử thách v1 cho trình duyệt
  KHÔNG có secure context (xem dưới): SHA-256(salt + n), giải bằng
  SHA-256 thuần JS (không cần WebCrypto), gửi kèm cùng trường
  `captcha`; server chấp nhận cả payload v2 lẫn v1.
- Khóa HMAC suy ra từ SECRET_KEY (không thêm biến môi trường mới).

Vì sao cần v1 (bài học 10/12): widget ALTCHA bắt buộc secure
context (HTTPS hoặc localhost) vì dùng WebCrypto — mở trang qua IP
LAN (điện thoại) hay IP Tailscale thì widget báo "Secure context
(HTTPS) required" và không fetch thử thách. Lúc đó frontend dùng
v1 (xem assets/sha256.js + auth.js) thay vì widget. Trên localhost
và production HTTPS thì widget v2 chạy bình thường.
Lưu ý đã kiểm chứng: widget v3 KHÔNG đưa payload vào `w.value`
(luôn '') mà nhét vào input ẩn `input[name="altcha"]` trong widget
— frontend phải đọc input ẩn đó (xem auth.js captchaValue()), đọc
`w.value` thì luôn thấy chưa giải xong.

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

import base64
import datetime
import hashlib
import hmac
import json
import time

from altcha import (
    Payload,
    PayloadV1,
    create_challenge,
    create_challenge_v1,
    derive_key_pbkdf2,
    verify_solution,
    verify_solution_v1,
)

ALGORITHM = "PBKDF2/SHA-256"
COST = 5000
CHALLENGE_TTL_SECONDS = 600  # thử thách hết hạn sau 10 phút

# v1 (dự phòng khi không có secure context): SHA-256(salt + n),
# tìm n trong [0, V1_MAX_NUMBER). Kỳ vọng ~50k lần băm — đủ nhẹ
# cho điện thoại, vẫn là proof-of-work thật.
V1_ALGORITHM = "SHA-256"
V1_MAX_NUMBER = 100000


def derive_captcha_key(secret_key: str) -> str:
    """Khóa HMAC riêng cho CAPTCHA, suy ra từ SECRET_KEY."""
    return hmac.new(
        secret_key.encode("utf-8"), b"altcha-captcha", hashlib.sha256
    ).hexdigest()


class AltchaCaptcha:
    """Phát thử thách + kiểm tra lời giải ALTCHA (v2 cho widget,
    v1 dự phòng cho trình duyệt không có secure context).

    Chống dùng lại: mỗi salt chỉ được chấp nhận 1 lần (thư viện
    không tự đốt thử thách nên mình tự ghi lại, giữ tối đa 10 phút).
    """

    def __init__(self, hmac_secret: str) -> None:
        self.hmac_secret = hmac_secret
        self._used: dict[str, float] = {}  # salt -> thời điểm dùng (unix)

    def create_challenge(self) -> dict:
        """Thử thách v2 mới, đúng JSON widget cần."""
        challenge = create_challenge(
            algorithm=ALGORITHM,
            cost=COST,
            derive_key=derive_key_pbkdf2,
            hmac_secret=self.hmac_secret,
            expires_at=int(time.time()) + CHALLENGE_TTL_SECONDS,
        )
        return challenge.to_dict()

    def create_challenge_v1(self) -> dict:
        """Thử thách v1 mới (SHA-256 thuần, không cần WebCrypto)."""
        challenge = create_challenge_v1(
            algorithm=V1_ALGORITHM,
            max_number=V1_MAX_NUMBER,
            hmac_key=self.hmac_secret,
            expires=datetime.datetime.now(datetime.timezone.utc)
            + datetime.timedelta(seconds=CHALLENGE_TTL_SECONDS),
        )
        return challenge.to_dict()

    def verify(self, payload_b64: str) -> bool:
        """Kiểm tra payload base64 (v2 của widget hoặc v1 dự phòng):
        chữ ký + lời giải + chưa hết hạn + chưa dùng rồi. Sai bất cứ
        gì cũng False."""
        try:
            raw = base64.urlsafe_b64decode(payload_b64 + "=" * (-len(payload_b64) % 4))
            data = json.loads(raw)
        except Exception:
            return False
        # v2: {"challenge": {"parameters": {...}, "signature": ...},
        #       "solution": {...}} — "parameters" nằm TRONG challenge.
        # v1: {"algorithm", "challenge": "<hex>", "number", "salt",
        #       "signature"} — challenge là chuỗi, không phải dict.
        challenge = data.get("challenge") if isinstance(data, dict) else None
        if isinstance(challenge, dict) and "parameters" in challenge:
            return self._verify_v2(payload_b64, data)
        if isinstance(challenge, str) and "number" in data:
            return self._verify_v1(payload_b64, data)
        return False

    def _verify_v2(self, payload_b64: str, data: dict) -> bool:
        try:
            payload = Payload.from_base64(payload_b64)
        except Exception:
            return False
        salt = payload.challenge.parameters.salt
        self._prune()
        if salt in self._used:
            return False
        result = verify_solution(
            payload_b64, self.hmac_secret, derive_key=derive_key_pbkdf2
        )
        if not result.verified:
            return False
        self._used[salt] = time.time()
        return True

    def _verify_v1(self, payload_b64: str, data: dict) -> bool:
        salt = data.get("salt", "")
        self._prune()
        if not salt or salt in self._used:
            return False
        verified, _error = verify_solution_v1(payload_b64, self.hmac_secret)
        if not verified:
            return False
        self._used[salt] = time.time()
        return True

    def _prune(self) -> None:
        cutoff = time.time() - CHALLENGE_TTL_SECONDS
        expired = [salt for salt, used_at in self._used.items() if used_at < cutoff]
        for salt in expired:
            del self._used[salt]
