"""Regression ranking tải một lần (Chủ tịch chốt 13/12).

Mở trang: một request period=all trả cả tuần/tháng/trọn đời.
Chuyển kỳ dùng cache client, không gọi mạng. Nút Tải lại có
cooldown chống spam; reload lỗi giữ dữ liệu cũ.
"""

import asyncio
import uuid
from pathlib import Path

from app.routers import ranking as ranking_router
from app.schemas import RankingAllOut

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/src/content/ranking/index.html").read_text(
    encoding="utf-8")


def run(coro):
    return asyncio.get_event_loop_policy().new_event_loop(
    ).run_until_complete(coro)


def test_period_all_returns_three_periods_one_call(monkeypatch):
    calls = []

    async def fake_period_ranking(session, *, period, me_id, limit):
        calls.append(period)
        return {
            "entries": [{
                "user_id": uuid.uuid4(), "rank": 1, "username": "a",
                "name": "A", "points": 10, "study_days": 1,
                "is_me": False,
            }],
            "me": None,
            "me_extra": None,
        }

    class FakeUsers:
        async def ranking(self, *, limit, include_user_id):
            calls.append("lifetime")
            return [{
                "user_id": uuid.uuid4(), "username": "a", "name": "A",
                "words": 5, "times": 6, "updated_at": None,
                "avatar_url": None,
            }]

    monkeypatch.setattr(
        ranking_router, "period_ranking", fake_period_ranking)
    ranking_router.RANKING_CACHE.invalidate()

    out = run(ranking_router.get_ranking(
        limit=100, period="all", me_id=None,
        users=FakeUsers(), session=None))

    assert isinstance(out, RankingAllOut)
    assert out.week.period == "week" and out.week.entries[0].points == 10
    assert out.month.period == "month"
    assert out.lifetime.period == "lifetime"
    assert out.lifetime.entries[0].words == 5
    assert calls == ["week", "month", "lifetime"]


def test_single_period_still_works(monkeypatch):
    async def fake_period_ranking(session, *, period, me_id, limit):
        return {"entries": [], "me": None, "me_extra": None}

    monkeypatch.setattr(
        ranking_router, "period_ranking", fake_period_ranking)
    out = run(ranking_router.get_ranking(
        limit=100, period="month", me_id=None,
        users=None, session=None))
    assert out.period == "month" and out.entries == []


def test_frontend_loads_once_and_tabs_use_client_cache():
    # Đúng một đường tải dữ liệu: period=all.
    assert SRC.count("/ranking/data?limit=100&period=all") == 1
    assert "period=' + period" not in SRC
    assert "period=\" + period" not in SRC
    # Chuyển kỳ chỉ applyPeriod từ CACHE, không load/fetch.
    tab_block = SRC.rsplit("tabEls.forEach", 1)[1].split("});")[0]
    assert "applyPeriod(b.dataset.period, true)" in tab_block  # A127 persist tab
    assert "loadAll" not in tab_block and "fetch" not in tab_block
    assert "var CACHE = null" in SRC
    assert "CACHE = data" in SRC


def test_reload_cooldown_anti_spam_and_keep_old_on_error():
    assert "RELOAD_COOLDOWN_MS = 10000" in SRC
    assert "if (LOADING) return Promise.resolve(false)" in SRC
    assert "Date.now() - LAST_LOAD_AT < RELOAD_COOLDOWN_MS" in SRC
    assert 'id="rkReload"' in SRC
    assert "reloadEl.disabled = true" in SRC
    # Reload lỗi giữ cache cũ thay vì xóa bảng.
    assert "đang hiện dữ liệu cũ" in SRC
