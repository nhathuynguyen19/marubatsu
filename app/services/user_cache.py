"""Cache user hiện tại trong tiến trình — TTL 30 giây.

Giám đốc Backend duyệt 11/12 (Bảo mật rà xong): get_current_user
trước đây đọc DB mọi request authed, mỗi vòng Frankfurt–Singapore
~0,4s. Cache snapshot nhỏ theo user_id trong 30 giây; khóa/xóa/
đổi role thì invalidate ngay ở service. Snapshot KHÔNG chứa
password_hash/reset token hash. Không cache âm (user không tồn
tại/bị khóa không vào cache). Giới hạn số mục, đầy thì loại mục
cũ nhất. Một tiến trình (1 worker) nên dict thường là đủ; đọc/ghi
đồng bộ trong event loop, không await giữa chừng.
"""

from __future__ import annotations

import time
from collections import OrderedDict
from uuid import UUID

from sqlalchemy import inspect as sa_inspect

from app.models import User

TTL_SECONDS = 30.0
MAX_ENTRIES = 1000

_SENSITIVE_FIELDS = {"password_hash", "reset_password_token_hash"}

_cache: OrderedDict[UUID, tuple[float, User]] = OrderedDict()


def _snapshot(user: User) -> User:
    """Bản sao nhỏ tách session, bỏ trường nhạy cảm."""
    values = {}
    for column in sa_inspect(User).columns:
        if column.key in _SENSITIVE_FIELDS:
            continue
        values[column.key] = getattr(user, column.key, None)
    snapshot = User(**values)
    snapshot.password_hash = ""
    if hasattr(snapshot, "reset_password_token_hash"):
        snapshot.reset_password_token_hash = None
    return snapshot


def get(user_id: UUID) -> User | None:
    entry = _cache.get(user_id)
    if entry is None:
        return None
    expires_at, snapshot = entry
    if expires_at <= time.monotonic():
        del _cache[user_id]
        return None
    _cache.move_to_end(user_id)
    return snapshot


def put(user: User) -> User:
    """Lưu snapshot của user hợp lệ (tồn tại, không bị khóa) và
    trả snapshot để caller dùng luôn — không cache âm."""
    snapshot = _snapshot(user)
    _cache[user.id] = (time.monotonic() + TTL_SECONDS, snapshot)
    _cache.move_to_end(user.id)
    while len(_cache) > MAX_ENTRIES:
        _cache.popitem(last=False)
    return snapshot


def invalidate(user_id: UUID) -> None:
    _cache.pop(user_id, None)


def clear() -> None:
    """Chỉ cho test."""
    _cache.clear()
