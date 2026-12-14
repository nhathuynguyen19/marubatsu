"""Regression ẩn khỏi bảng xếp hạng (Chủ tịch duyệt 14/12).

Exact-sequence bật -> ẩn -> bật: công khai thấy mình; ẩn thì
entries công khai không còn mình nhưng me/me_hidden giữ điểm +
hạng tham chiếu; bật lại thấy mình. Mặc định NULL chưa chốt:
SQL chỉ ẩn khi ranking_public IS FALSE.
"""

import asyncio
import uuid
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import sqlalchemy as sa

from app.models import User
from app.services import ranking as ranking_svc
from app.services.ranking_cache import RANKING_CACHE

NOW = datetime(2026, 12, 14, 3, 0, tzinfo=timezone.utc)
ROOT = Path(__file__).resolve().parents[1]


def run(coro):
    return asyncio.get_event_loop_policy().new_event_loop(
    ).run_until_complete(coro)


class FakeSession:
    """Mô phỏng DB: public rows lọc ranking_public=False như SQL."""

    def __init__(self):
        self.me_id = uuid.uuid4()
        self.other_id = uuid.uuid4()
        self.ranking_public = None  # chưa chốt mặc định

    def _row(self, uid, username, points, public):
        return SimpleNamespace(
            id=uid, username=username, name=username.title(),
            avatar_url=None, ranking_public=public, points=points,
            study_days=1, reached_at=None,
        )

    async def execute(self, stmt):
        sql = str(stmt)
        me = self._row(self.me_id, "minh", 30, self.ranking_public)
        other = self._row(self.other_id, "binh", 10, None)
        if "users.id =" in sql:  # dòng của chính mình
            return SimpleNamespace(all=lambda: [me])
        rows = [r for r in (me, other)
                if r.ranking_public is not False]
        return SimpleNamespace(all=lambda: rows)

    async def get(self, model, key):
        return SimpleNamespace(league=0)

    async def scalar(self, stmt):
        return 0

    async def commit(self):
        pass


def test_toggle_public_hidden_public_exact_sequence():
    RANKING_CACHE.clear()
    session = FakeSession()

    async def load():
        RANKING_CACHE.clear()  # endpoint invalidate khi bật/tắt
        return await ranking_svc.period_ranking(
            session, period="week", me_id=session.me_id, now=NOW)

    # 1. NULL chưa chốt mặc định: vẫn công khai như hiện hành.
    data = run(load())
    assert [e["username"] for e in data["entries"]] == ["minh", "binh"]
    assert data["me_hidden"] is False
    assert data["me"]["points"] == 30

    # 2. Ẩn: entries công khai mất mình, điểm/hạng riêng vẫn giữ.
    session.ranking_public = False
    data = run(load())
    assert [e["username"] for e in data["entries"]] == ["binh"]
    assert data["me_hidden"] is True
    assert data["me"]["username"] == "minh"
    assert data["me"]["points"] == 30
    assert data["me"]["rank"] == 1  # hạng tham chiếu so bảng công khai
    assert data["me_extra"]["ranking_public"] is False

    # Khách xem bảng công khai cũng không thấy người đang ẩn.
    RANKING_CACHE.clear()
    guest = run(ranking_svc.period_ranking(
        session, period="week", me_id=None, now=NOW))
    assert [e["username"] for e in guest["entries"]] == ["binh"]
    assert guest["me"] is None

    # 3. Bật lại: thấy mình trở lại, hết cờ ẩn.
    session.ranking_public = True
    data = run(load())
    assert [e["username"] for e in data["entries"]] == ["minh", "binh"]
    assert data["me_hidden"] is False
    RANKING_CACHE.clear()


def test_public_filter_only_hides_false_not_null():
    stmt = sa.select(User.id).where(ranking_svc._public_user_filter())
    sql = str(stmt.compile(
        dialect=sa.dialects.postgresql.dialect(),
        compile_kwargs={"literal_binds": True},
    )).lower()
    assert "ranking_public is not false" in sql


def test_lifetime_endpoint_frontend_migration_contract():
    repo = (ROOT / "app/repositories/postgres/users.py").read_text()
    assert "User.ranking_public.is_not(False)" in repo
    router = (ROOT / "app/routers/ranking.py").read_text()
    assert "me_hidden_row" in router  # ẩn không chèn bảng trọn đời
    auth = (ROOT / "app/routers/auth.py").read_text()
    assert '"/me/ranking-public"' in auth
    assert "invalidate_ranking_cache()" in auth
    profile = (
        ROOT / "frontend/src/content/profile/index.html"
    ).read_text()
    assert "rankingPublicToggle" in profile
    assert "/auth/me/ranking-public" in profile
    # Khoa snapshot phai khop trang xep hang, khong thi an xong
    # van thay bang cu (QA live 14/12).
    assert "marubatsu-ranking-snapshot-v1" in profile
    ranking_page = (
        ROOT / "frontend/src/content/ranking/index.html"
    ).read_text()
    assert "MY_HIDDEN" in ranking_page
    assert "Bạn đang ẩn khỏi bảng công khai" in ranking_page
    migration = (
        ROOT / "alembic/versions/c35d6e7f8a9b_v35_ranking_public.py"
    ).read_text()
    assert 'down_revision = "b34c5d6e7f8a"' in migration
    assert "nullable=True" in migration  # chưa chốt mặc định
    # League: người ẩn giữ league, không chiếm suất người khác.
    svc = (ROOT / "app/services/ranking.py").read_text()
    assert "prev_user.ranking_public is False" in svc
