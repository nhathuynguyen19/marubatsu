"""So khớp ETag cho If-None-Match theo RFC 9110 (so khớp yếu).

Proxy/cache trung gian có thể làm yếu ETag mạnh thành W/"..." khi
biến đổi nội dung (nén/giải nén), nên server không được so khớp
nguyên văn: bỏ tiền tố W/ ở cả hai phía rồi so opaque-tag, nhận
danh sách ngăn phẩy và "*".
"""

from __future__ import annotations


def _opaque_tag(etag: str) -> str:
    tag = etag.strip()
    if tag.startswith("W/"):
        tag = tag[2:].strip()
    return tag


def if_none_match_matches(header: str | None, etag: str) -> bool:
    """True khi If-None-Match khớp ETag hiện tại (so khớp yếu)."""
    if not header:
        return False
    current = _opaque_tag(etag)
    for candidate in header.split(","):
        candidate = candidate.strip()
        if candidate == "*":
            return True
        if candidate and _opaque_tag(candidate) == current:
            return True
    return False
