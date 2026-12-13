"""Truy vết tải dữ liệu bất thường (chống crawl — Chủ tịch chốt 13/12/2026).

Nguyên tắc đã chốt: chống crawl CHỈ bằng điều khoản (/terms-of-use) +
truy vết. KHÔNG mã hóa cache, KHÔNG DRM, KHÔNG phân trang gây chậm,
KHÔNG chặn thêm người học thật. Module này chỉ QUAN SÁT:

- Đếm trong RAM (không chạm DB, không đệm response) các request tải
  dữ liệu hàng loạt theo dấu vân tay đã băm của địa chỉ mạng.
- Vượt ngưỡng bất thường trong cửa sổ trượt 10 phút thì ghi MỘT cảnh
  báo cho Admin (bảng abuse_alerts, V34) + một dòng log WARNING.
  Ghi cảnh báo chạy nền (asyncio task), lỗi ghi không ảnh hưởng
  response của người dùng.
- Riêng tư tối thiểu: KHÔNG lưu IP thô. Chỉ lưu ip_hash (HMAC-SHA256
  với khóa máy chủ, cắt 32 hex), dải mạng đã che (IPv4 /24, IPv6 /48),
  User-Agent rút gọn 120 ký tự, thống kê đường dẫn + điểm số.
  Không lưu query string, header khác, body, token hay nội dung học.
- Cảnh báo tự xóa sau 90 ngày (prune khi ghi cảnh báo mới).

Ngưỡng (người học thật khó chạm): dùng thường chỉ tải /catalog/full
hoặc /sync/full ~1 lần mỗi lần mở lạnh, delta vài lần/giờ. Crawl thì
tải full lặp lại hoặc liệt kê lần lượt từng bài/từng từ.

- Điểm tải hàng loạt >= 60 trong 10 phút (full=10, delta/kanji/
  characters/grammar=4, liệt kê bài=2, chi tiết từng mục=1), hoặc
- >= 6 lần tải full (/catalog/full + /sync/full) trong 10 phút, hoặc
- >= 40 đường dẫn chi tiết KHÁC NHAU trong 10 phút (liệt kê).

Mỗi dấu vân tay chỉ cảnh báo 1 lần cho tới khi cửa sổ nguội hẳn
(không còn request hàng loạt trong 10 phút) — tránh spam cảnh báo.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import ipaddress
import logging
import re
import time
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any

logger = logging.getLogger("app.abuse_trace")

WINDOW_SECONDS = 600  # cửa sổ trượt 10 phút
SCORE_THRESHOLD = 60
FULL_THRESHOLD = 6
DISTINCT_DETAIL_THRESHOLD = 40
RETENTION_DAYS = 90
_MAX_TRACKED = 4096  # trần bộ nhớ: quá thì bỏ dấu vân tay cũ nhất

# Đường dẫn tải dữ liệu hàng loạt -> điểm. Khớp tiền tố, kiểm tra
# theo thứ tự dài trước ngắn sau.
_BULK_WEIGHTS: tuple[tuple[str, int], ...] = (
    ("/catalog/full", 10),
    ("/sync/full", 10),
    ("/catalog/delta", 4),
    ("/sync/delta", 4),
    ("/catalog/kanji", 4),
    ("/catalog/characters", 4),
    ("/catalog/grammar", 4),
    ("/catalog/foundations", 2),
    ("/catalog/lessons", 2),
    ("/catalog/courses", 2),
    ("/catalog/words", 1),
)
_FULL_PATHS = ("/catalog/full", "/sync/full")
# Chi tiết từng mục: /catalog/lessons/<id>/..., /catalog/words/<id>...
_DETAIL_RE = re.compile(
    r"^/catalog/(lessons|words|courses|grammar|foundations)/[^/]+"
)


def bulk_weight(path: str) -> int:
    """Điểm tải hàng loạt của một đường dẫn; 0 = không theo dõi."""
    for prefix, weight in _BULK_WEIGHTS:
        if path == prefix or path.startswith(prefix + "/"):
            return weight
    return 0


def mask_ip(ip: str) -> str:
    """Che địa chỉ mạng: IPv4 -> a.b.c.0/24, IPv6 -> 3 nhóm đầu::/48."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return "unknown"
    if isinstance(addr, ipaddress.IPv4Address):
        parts = ip.split(".")
        return ".".join(parts[:3] + ["0"]) + "/24"
    groups = addr.exploded.split(":")
    return ":".join(groups[:3]) + "::/48"


def ip_fingerprint(ip: str, secret: str) -> str:
    """Dấu vân tay HMAC của IP — nhận diện kẻ lặp lại mà không lưu IP thô."""
    return hmac.new(
        secret.encode("utf-8"), ip.encode("utf-8"), hashlib.sha256
    ).hexdigest()[:32]


class _Window:
    __slots__ = ("events", "alerted", "last_seen")

    def __init__(self) -> None:
        # (timestamp, path, weight)
        self.events: deque[tuple[float, str, int]] = deque()
        self.alerted = False
        self.last_seen = 0.0


class AbuseTracker:
    """Bộ đếm cửa sổ trượt trong RAM; thuần logic, test độc lập được."""

    def __init__(
        self,
        window_seconds: float = WINDOW_SECONDS,
        score_threshold: int = SCORE_THRESHOLD,
        full_threshold: int = FULL_THRESHOLD,
        distinct_detail_threshold: int = DISTINCT_DETAIL_THRESHOLD,
    ) -> None:
        self.window_seconds = window_seconds
        self.score_threshold = score_threshold
        self.full_threshold = full_threshold
        self.distinct_detail_threshold = distinct_detail_threshold
        self._windows: dict[str, _Window] = {}

    def observe(
        self, fingerprint: str, path: str, now: float | None = None
    ) -> dict[str, Any] | None:
        """Ghi một request; trả dict cảnh báo khi vừa vượt ngưỡng.

        Trả None khi bình thường hoặc đã cảnh báo trong đợt này.
        """
        weight = bulk_weight(path)
        if weight == 0:
            return None
        now = time.monotonic() if now is None else now
        win = self._windows.get(fingerprint)
        if win is None:
            if len(self._windows) >= _MAX_TRACKED:
                oldest = min(
                    self._windows, key=lambda k: self._windows[k].last_seen
                )
                del self._windows[oldest]
            win = _Window()
            self._windows[fingerprint] = win
        # Cửa sổ nguội hẳn -> đợt mới, được cảnh báo lại.
        if win.events and now - win.events[-1][0] > self.window_seconds:
            win.events.clear()
            win.alerted = False
        win.events.append((now, path, weight))
        win.last_seen = now
        cutoff = now - self.window_seconds
        while win.events and win.events[0][0] < cutoff:
            win.events.popleft()
        if win.alerted:
            return None
        score = sum(w for _, _, w in win.events)
        full_count = sum(1 for _, p, _ in win.events if p in _FULL_PATHS)
        detail_paths = {p for _, p, _ in win.events if _DETAIL_RE.match(p)}
        reasons = []
        if score >= self.score_threshold:
            reasons.append("bulk_score")
        if full_count >= self.full_threshold:
            reasons.append("repeated_full_download")
        if len(detail_paths) >= self.distinct_detail_threshold:
            reasons.append("enumeration")
        if not reasons:
            return None
        win.alerted = True
        path_counts: dict[str, int] = {}
        for _, p, _ in win.events:
            # Gộp chi tiết từng mục theo mẫu để không lưu danh sách id dài.
            key = _DETAIL_RE.sub(r"/catalog/\1/{id}", p)
            path_counts[key] = path_counts.get(key, 0) + 1
        return {
            "reasons": reasons,
            "score": score,
            "full_count": full_count,
            "distinct_detail_paths": len(detail_paths),
            "request_count": len(win.events),
            "window_seconds": int(self.window_seconds),
            "path_counts": path_counts,
        }


# Kiểu ASGI đơn giản (như app.request_timing).
Receive = Callable[..., Awaitable[Any]]
Send = Callable[..., Awaitable[Any]]
ASGIApp = Callable[[Any, Receive, Send], Awaitable[None]]
# Sink ghi cảnh báo: async callable nhận dict cảnh báo đầy đủ.
AlertSink = Callable[[dict[str, Any]], Awaitable[None]]


class AbuseTraceMiddleware:
    """ASGI thuần: quan sát request GET tải hàng loạt, không đệm/chặn.

    `secret` để băm IP; `sink` ghi cảnh báo (mặc định ghi DB qua
    session factory của app). Sink chạy trong task nền — response
    không chờ DB, lỗi sink chỉ log.
    """

    def __init__(
        self,
        app: ASGIApp,
        secret: str = "marubatsu-abuse-trace",
        sink: AlertSink | None = None,
        tracker: AbuseTracker | None = None,
    ) -> None:
        self.app = app
        self.secret = secret
        self.sink = sink
        self.tracker = tracker or AbuseTracker()

    async def __call__(self, scope: Any, receive: Receive, send: Send) -> None:
        if scope.get("type") == "http" and scope.get("method") == "GET":
            path = scope.get("path", "")
            if bulk_weight(path):
                self._observe(scope, path)
        await self.app(scope, receive, send)

    def _observe(self, scope: Any, path: str) -> None:
        client = scope.get("client") or ("unknown", 0)
        ip = str(client[0]) if client else "unknown"
        fingerprint = ip_fingerprint(ip, self.secret)
        alert = self.tracker.observe(fingerprint, path)
        if alert is None:
            return
        headers = {
            k.decode("latin-1").lower(): v.decode("latin-1")
            for k, v in scope.get("headers", [])
        }
        alert.update(
            ip_hash=fingerprint,
            ip_masked=mask_ip(ip),
            user_agent=headers.get("user-agent", "")[:120],
        )
        logger.warning(
            "abuse_alert reasons=%s score=%s full=%s distinct=%s "
            "ip_masked=%s ip_hash=%s",
            ",".join(alert["reasons"]),
            alert["score"],
            alert["full_count"],
            alert["distinct_detail_paths"],
            alert["ip_masked"],
            fingerprint[:12],
        )
        if self.sink is not None:
            task = asyncio.ensure_future(self._run_sink(alert))
            task.add_done_callback(lambda t: t.exception())

    async def _run_sink(self, alert: dict[str, Any]) -> None:
        try:
            await self.sink(alert)  # type: ignore[misc]
        except Exception:
            logger.exception("abuse_alert sink failed")


async def save_alert_to_db(alert: dict[str, Any]) -> None:
    """Sink mặc định: ghi abuse_alerts + prune cảnh báo quá 90 ngày."""
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import delete

    from app.db import AsyncSessionLocal
    from app.models.abuse import AbuseAlert

    async with AsyncSessionLocal() as session:
        session.add(
            AbuseAlert(
                ip_hash=alert["ip_hash"],
                ip_masked=alert["ip_masked"],
                user_agent=alert.get("user_agent") or None,
                reasons=alert["reasons"],
                score=alert["score"],
                full_count=alert["full_count"],
                distinct_detail_paths=alert["distinct_detail_paths"],
                request_count=alert["request_count"],
                window_seconds=alert["window_seconds"],
                path_counts=alert["path_counts"],
            )
        )
        cutoff = datetime.now(timezone.utc) - timedelta(days=RETENTION_DAYS)
        await session.execute(
            delete(AbuseAlert).where(AbuseAlert.created_at < cutoff)
        )
        await session.commit()
