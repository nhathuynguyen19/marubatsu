"""Cache ranking backend theo sự kiện — TTL dự phòng 20 giây.

Chủ tịch duyệt 16:56 13/12/2026. Chỉ cache phần CÔNG KHAI dùng
chung (entries tuần/tháng/trọn đời, đã ẩn tài khoản QA/kiểm thử);
`me`/`me_extra` riêng từng user không vào cache này.

- Chuyển tab qua lại trong TTL: không query DB lặp.
- Sự kiện chấm điểm commit xong: invalidate ngay (grading gọi
  `invalidate_ranking_cache()`), lần mở/chuyển tab kế tiếp thấy
  điểm mới, không chờ TTL.
- TTL 20 giây là lưới dự phòng cho thay đổi ngoài đường chấm
  (đổi tên/avatar, SQL tay, instance khác sau này).
- Single-flight: nhiều request cùng kỳ khi cache lạnh chỉ một
  query DB; generation chống ghi đè snapshot cũ nếu invalidate
  xảy ra giữa lúc đang tải.
- Một tiến trình (Koyeb 1 worker) nên RAM dict là đủ; nhiều
  instance sau này cần version counter/Redis (ghi packet).
"""

from __future__ import annotations

import asyncio
import copy
import time
from typing import Awaitable, Callable

TTL_SECONDS = 20.0


class RankingCache:
    def __init__(self, ttl: float = TTL_SECONDS) -> None:
        self.ttl = ttl
        self._store: dict[str, tuple[float, object]] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self._generation = 0
        self.hits = 0
        self.misses = 0
        self.loads = 0

    def _fresh(self, key: str):
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if expires_at <= time.monotonic():
            del self._store[key]
            return None
        return value

    async def get_or_load(
        self, key: str, loader: Callable[[], Awaitable[object]]
    ):
        value = self._fresh(key)
        if value is not None:
            self.hits += 1
            return copy.deepcopy(value)
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            # Request khác có thể đã nạp xong trong lúc chờ lock.
            value = self._fresh(key)
            if value is not None:
                self.hits += 1
                return copy.deepcopy(value)
            self.misses += 1
            self.loads += 1
            generation = self._generation
            value = await loader()
            # Invalidate giữa lúc tải (vừa có người chấm): snapshot
            # có thể cũ, trả cho request này nhưng không lưu cache.
            if generation == self._generation:
                self._store[key] = (
                    time.monotonic() + self.ttl,
                    copy.deepcopy(value),
                )
            return copy.deepcopy(value)

    def invalidate(self, periods: tuple[str, ...] | None = None) -> None:
        """Xóa cache; periods None = mọi kỳ (week/month/lifetime)."""
        self._generation += 1
        if periods is None:
            self._store.clear()
            return
        prefixes = tuple(f"{p}:" for p in periods)
        for key in list(self._store):
            if key.startswith(prefixes):
                del self._store[key]

    def clear(self) -> None:
        self.invalidate()
        self.hits = self.misses = self.loads = 0


RANKING_CACHE = RankingCache()


def invalidate_ranking_cache(
    periods: tuple[str, ...] | None = None,
) -> None:
    RANKING_CACHE.invalidate(periods)
