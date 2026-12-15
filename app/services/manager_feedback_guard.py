"""Guard trả lời góp ý của Manager — trích tối thiểu cho đợt 3.

Release-thử audit API spam đợt 3 trên main: Manager service đầy đủ
(nháp/role/2FA/chuông) chưa có trên main, nhưng PATCH góp ý với
actor_role="manager" phải qua đúng guard như Manager service trên
dev (trần 30/giờ + 100/ngày dùng chung bộ đếm này, validate
link/script/Cf, cửa sổ sửa 15 phút, chuyển trạng thái). Module này
chỉ chứa guard đó, không kéo tính năng Manager vào.

Khi Manager deploy lên main: Manager service phải dùng chung module
này (cùng bộ đếm `_rate`) thay vì định nghĩa lại, nếu không trần
trả lời bị tách hai bộ đếm và đường vòng qua quay lại.
"""

from __future__ import annotations

import re
import time
import unicodedata
from collections import defaultdict
from urllib.parse import urlparse
from uuid import UUID

from app.services.common import has_format_chars
from app.services.errors import RateLimitedError, ValidationError

FEEDBACK_REPLY_MAX = 5000
FEEDBACK_REPLY_PER_HOUR = 30
FEEDBACK_REPLY_PER_DAY = 100
REPLY_EDIT_MINUTES = 15
ALLOWED_LINK_HOSTS = {
    "marubatsu.koyeb.app",
    "coloured-layne-nhathuynguyen-3633355c.cloud.mistral.run",
}
FEEDBACK_TRANSITIONS = {
    "new": {"in_progress", "resolved", "closed"},
    "in_progress": {"resolved", "closed", "new"},
    "resolved": {"closed", "in_progress"},
    "closed": {"in_progress"},
}

_rate: dict[tuple, list[float]] = defaultdict(list)


def rate_limit(kind: str, user_id: UUID, per_hour: int,
               per_day: int | None = None) -> None:
    now = time.time()
    hits = [t for t in _rate[(kind, user_id)] if now - t < 86400]
    if len([t for t in hits if now - t < 3600]) >= per_hour or (
        per_day and len(hits) >= per_day
    ):
        _rate[(kind, user_id)] = hits
        raise RateLimitedError("Thao tác quá nhanh — thử lại sau.")
    hits.append(now)
    _rate[(kind, user_id)] = hits


def validate_reply(reply: str) -> str:
    reply = unicodedata.normalize("NFC", (reply or "").strip())
    if not reply or len(reply) > FEEDBACK_REPLY_MAX:
        raise ValidationError(
            f"Phản hồi cần 1–{FEEDBACK_REPLY_MAX} ký tự."
        )
    if has_format_chars(reply) or re.search(
        r"<\s*(script|iframe|img|a)\b|javascript\s*:",
        reply, re.IGNORECASE,
    ):
        raise ValidationError("Phản hồi chỉ nhận văn bản thuần.")
    for url in re.findall(r"https?://[^\s)]+", reply):
        parsed = urlparse(url)
        if parsed.scheme != "https" or (
            parsed.hostname not in ALLOWED_LINK_HOSTS
        ):
            raise ValidationError(
                "Chỉ được link https tới domain Marubatsu."
            )
    return reply
