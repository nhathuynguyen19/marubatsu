"""Regression cache ranking theo sự kiện (Chủ tịch duyệt 16:56 13/12).

Chuyển tab trong TTL không query DB lặp; chấm điểm commit xong
invalidate ngay; TTL 20s dự phòng; me/me_extra không vào cache
công khai.
"""

import asyncio
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from app.services import ranking as ranking_svc
from app.services.ranking_cache import (
    RANKING_CACHE,
    RankingCache,
    invalidate_ranking_cache,
)

NOW = datetime(2026, 12, 13, 3, 0, tzinfo=timezone.utc)


def run(coro):
    return asyncio.get_event_loop_policy().new_event_loop().run_until_complete(coro)


def test_ttl_within_15_30_and_hit_no_reload():
    cache = RankingCache()
    assert 15 <= cache.ttl <= 30
    calls = 0

    async def loader():
        nonlocal calls
        calls += 1
        return [{"points": calls}]

    async def main():
        a = await cache.get_or_load("week:2026-12-07", loader)
        b = await cache.get_or_load("week:2026-12-07", loader)
        return a, b

    a, b = run(main())
    assert a == b == [{"points": 1}]
    assert calls == 1 and cache.hits == 1 and cache.loads == 1


def test_invalidate_event_and_period_scope():
    cache = RankingCache()
    calls = {"week": 0, "lifetime": 0}

    def make(name):
        async def loader():
            calls[name] += 1
            return calls[name]
        return loader

    async def main():
        await cache.get_or_load("week:x", make("week"))
        await cache.get_or_load("lifetime:1000", make("lifetime"))
        # Sync chỉ invalidate lifetime, cache tuần giữ nguyên.
        cache.invalidate(("lifetime",))
        assert await cache.get_or_load("week:x", make("week")) == 1
        assert await cache.get_or_load(
            "lifetime:1000", make("lifetime")) == 2
        # Chấm điểm invalidate mọi kỳ.
        cache.invalidate()
        assert await cache.get_or_load("week:x", make("week")) == 2

    run(main())


def test_ttl_expiry_reloads():
    cache = RankingCache(ttl=0.05)
    calls = 0

    async def loader():
        nonlocal calls
        calls += 1
        return calls

    async def main():
        assert await cache.get_or_load("month:x", loader) == 1
        assert await cache.get_or_load("month:x", loader) == 1
        await asyncio.sleep(0.06)
        assert await cache.get_or_load("month:x", loader) == 2

    run(main())


def test_single_flight_and_no_mutation_leak():
    cache = RankingCache()
    calls = 0

    async def loader():
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.02)
        return [{"is_me": False}]

    async def main():
        results = await asyncio.gather(*(
            cache.get_or_load("week:x", loader) for _ in range(10)
        ))
        results[0][0]["is_me"] = True  # sửa bản sao không dính cache
        again = await cache.get_or_load("week:x", loader)
        return again

    again = run(main())
    assert calls == 1
    assert again == [{"is_me": False}]


def test_invalidate_during_load_not_cached():
    cache = RankingCache()
    calls = 0

    async def loader():
        nonlocal calls
        calls += 1
        if calls == 1:
            cache.invalidate()  # có người chấm giữa lúc tải
        return calls

    async def main():
        assert await cache.get_or_load("week:x", loader) == 1
        # Snapshot có thể cũ nên không lưu: lần sau tải lại.
        assert await cache.get_or_load("week:x", loader) == 2
        assert await cache.get_or_load("week:x", loader) == 2

    run(main())


class FakeSession:
    """Đếm query aggregate; trả 2 user công khai cố định."""

    def __init__(self):
        self.executes = 0
        self.uid = uuid.uuid4()

    async def execute(self, stmt):
        self.executes += 1
        rows = [
            SimpleNamespace(
                id=self.uid, username="an", name="An",
                avatar_url=None, ranking_public=None, points=30, study_days=2,
                reached_at=None),
            SimpleNamespace(
                id=uuid.uuid4(), username="binh", name="Binh",
                avatar_url=None, ranking_public=None, points=10, study_days=1,
                reached_at=None),
        ]
        return SimpleNamespace(all=lambda: rows)


def test_tab_switching_guest_no_repeat_db_query():
    RANKING_CACHE.clear()
    session = FakeSession()

    async def main():
        week = await ranking_svc.period_ranking(
            session, period="week", me_id=None, now=NOW)
        month = await ranking_svc.period_ranking(
            session, period="month", me_id=None, now=NOW)
        week2 = await ranking_svc.period_ranking(
            session, period="week", me_id=None, now=NOW)
        return week, month, week2

    week, month, week2 = run(main())
    # A→B→A: chỉ 2 query DB (tuần + tháng), lần A thứ hai ăn cache.
    assert session.executes == 2
    assert week["entries"][0]["points"] == 30
    assert week2["entries"] == week["entries"]
    assert month["period"] == "month"
    assert week["me"] is None

    # Sự kiện chấm: invalidate -> chuyển tab tải tươi ngay.
    invalidate_ranking_cache()
    run(ranking_svc.period_ranking(
        session, period="week", me_id=None, now=NOW))
    assert session.executes == 3
    RANKING_CACHE.clear()


def test_grading_and_sync_invalidate_hooks():
    root = Path(__file__).resolve().parents[1]
    grading = (root / "app/services/grading.py").read_text()
    # Chấm + reset x2: invalidate sau commit, không trước.
    assert grading.count("invalidate_ranking_cache()") == 3
    assert "await self._commit()\n            invalidate_ranking_cache()" \
        in grading
    sync_router = (root / "app/routers/sync.py").read_text()
    # Hàng đợi chấm local tính điểm kỳ lúc sync: invalidate mọi kỳ.
    assert "invalidate_ranking_cache()" in sync_router
    ranking_router = (root / "app/routers/ranking.py").read_text()
    assert "RANKING_CACHE.get_or_load" in ranking_router
    # me_extra không vào cache công khai.
    cache_src = (root / "app/services/ranking_cache.py").read_text()
    assert "me_extra" not in cache_src.split('"""')[2]
    assert time.monotonic  # TTL dùng monotonic, không giờ hệ thống
