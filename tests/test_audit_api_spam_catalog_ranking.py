"""Audit API spam đợt 5 — catalog/lookup/ranking đọc nặng (Chủ tịch
22:12 15/12/2026).

Exact-sequence các đường lọt sau đợt 0-4:
- GET /catalog/delta + /sync/delta since=epoch trả gần toàn bộ Kho
  nhưng chỉ giới hạn chung 50/phút, vòng qua trần full 10/phút +
  hàng đợi nặng.
- GET /catalog/foundations quét DB toàn bảng mỗi request dù RAM
  cache đã có foundations công khai.
- GET /catalog/kanji?include_stroke_data=true không limit trả
  stroke_data toàn bộ kanji trong 1 payload.
- GET /ranking/data limit tới 2000 (frontend dùng 100) và user đã
  có league vẫn commit DB mỗi request đọc.
Không spam production: fake service/session, dữ liệu giả.
"""

from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

from fastapi.testclient import TestClient

from tests.world import run

EPOCH = "1970-01-01T00:00:00Z"
NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)


def _delta(since):
    return {"since": since, "now": NOW}


def test_catalog_delta_epoch_rate_limited_like_full():
    from app.main import app
    from app.routers import deps as deps_mod

    calls = []

    class FakeCatalog:
        async def get_catalog_delta(self, *, since):
            calls.append(since)
            return _delta(since)

    app.dependency_overrides[deps_mod.get_catalog_service] = (
        lambda: FakeCatalog()
    )
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            for _ in range(10):
                r = client.get(f"/catalog/delta?since={EPOCH}")
                assert r.status_code == 200, r.text
            r = client.get(f"/catalog/delta?since={EPOCH}")
            assert r.status_code == 429, r.text
            assert r.json()["code"] == "rate_limited"
            assert r.headers.get("Retry-After") == "60"
            assert len(calls) == 10
    finally:
        app.dependency_overrides.clear()


def _fake_jwt(user_id):
    payload = base64.urlsafe_b64encode(
        json.dumps({"sub": str(user_id)}).encode()
    ).decode().rstrip("=")
    return f"eyJhbGciOiJIUzI1NiJ9.{payload}.sig"


def test_sync_delta_rate_limited_per_user():
    from app.main import app
    from app.routers import deps as deps_mod

    user_a, user_b = uuid.uuid4(), uuid.uuid4()
    calls = []

    class FakeSync:
        async def get_delta(self, *, user_id, since):
            calls.append(user_id)
            return _delta(since)

    app.dependency_overrides[deps_mod.get_sync_service] = (
        lambda: FakeSync()
    )
    app.dependency_overrides[deps_mod.get_current_user] = (
        lambda: SimpleNamespace(id=user_a)
    )
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            headers = {"Authorization": f"Bearer {_fake_jwt(user_a)}"}
            for _ in range(10):
                r = client.get(
                    f"/sync/delta?since={EPOCH}", headers=headers
                )
                assert r.status_code == 200, r.text
            r = client.get(f"/sync/delta?since={EPOCH}", headers=headers)
            assert r.status_code == 429, r.text
            assert r.headers.get("Retry-After") == "60"
            # User khác cùng IP/NAT không bị khóa oan.
            app.dependency_overrides[deps_mod.get_current_user] = (
                lambda: SimpleNamespace(id=user_b)
            )
            r = client.get(
                f"/sync/delta?since={EPOCH}",
                headers={"Authorization": f"Bearer {_fake_jwt(user_b)}"},
            )
            assert r.status_code == 200, r.text
            assert calls.count(user_a) == 10
    finally:
        app.dependency_overrides.clear()


def _foundation(topic, *, group="Nhóm", sort=0, deleted=False,
                public=True, tags=None):
    return SimpleNamespace(
        id=uuid.uuid4(), topic=topic, group_name=group,
        sort_order=sort, is_deleted=deleted, is_public=public,
        level="A1", tags=tags or [], summary="tóm tắt giả",
        search_keywords="",
    )


def test_public_foundations_served_from_ram_cache_not_db_scan():
    from app.services.catalog import DefaultCatalogService

    rows = [
        _foundation("B bài", sort=2),
        _foundation("A bài", sort=1),
        _foundation("Đã xóa", deleted=True),
        _foundation("Ẩn", public=False),
    ]
    repo_calls = []

    class CountingRepo:
        async def list(self, **kwargs):
            repo_calls.append(kwargs)
            return []

    svc = object.__new__(DefaultCatalogService)
    svc._foundations = CountingRepo()
    svc._cache = SimpleNamespace(
        available=True,
        foundations={row.id: row for row in rows},
    )

    async def _use_cache():
        return True

    svc._use_cache = _use_cache
    items, total = run(svc.list_foundations(is_deleted=False, limit=10000, public_only=True))
    # RAM cache chỉ chứa dòng công khai chưa xóa như preload thật;
    # lọc thêm is_deleted/is_public phòng dòng lệch, sort như DB.
    assert [x.topic for x in items] == ["A bài", "B bài"]
    assert total == 2
    assert repo_calls == []
    # Tìm q vẫn lọc trên RAM, không quét DB.
    items, total = run(svc.list_foundations(
        is_deleted=False, limit=10000, q="A bài", public_only=True))
    assert [x.topic for x in items] == ["A bài"] and total == 1
    assert repo_calls == []


def test_kanji_stroke_data_payload_capped():
    from app.main import app
    from app.routers import deps as deps_mod

    captured = {}

    class FakeCatalog:
        async def list_kanji_page(self, **kwargs):
            captured.update(kwargs)
            return [], 999

    app.dependency_overrides[deps_mod.get_catalog_service] = (
        lambda: FakeCatalog()
    )
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            r = client.get("/catalog/kanji?include_stroke_data=true")
            assert r.status_code == 200, r.text
            assert captured["limit"] == 200
            assert r.headers.get("X-Limit") == "200"
            # Truyền limit lớn kèm stroke_data vẫn bị kẹp trần.
            r = client.get(
                "/catalog/kanji?include_stroke_data=true&limit=2000"
            )
            assert r.status_code == 200, r.text
            assert captured["limit"] == 200
            # Không stroke_data giữ tương thích cũ (toàn bộ/limit lớn).
            r = client.get("/catalog/kanji?limit=2000")
            assert r.status_code == 200, r.text
            assert captured["limit"] == 2000
    finally:
        app.dependency_overrides.clear()


def test_ranking_limit_capped_to_frontend_need():
    from app.main import app
    from app.routers import deps as deps_mod
    from app.db import get_session

    class FakeUsers:
        async def ranking(self, **kwargs):
            return []

    app.dependency_overrides[deps_mod.get_user_repository] = (
        lambda: FakeUsers()
    )
    app.dependency_overrides[deps_mod.get_optional_user_id] = (
        lambda: None
    )
    app.dependency_overrides[get_session] = lambda: None
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            r = client.get("/ranking/data?period=lifetime&limit=200")
            assert r.status_code == 200, r.text
            r = client.get("/ranking/data?period=lifetime&limit=201")
            assert r.status_code == 422, r.text
    finally:
        app.dependency_overrides.clear()


def test_ranking_read_no_commit_when_league_member_exists(monkeypatch):
    from app.services import ranking as ranking_svc

    me_id = uuid.uuid4()
    member = SimpleNamespace(league=1, group_no=0)
    commits = []

    class FakeSession:
        new = ()
        dirty = ()

        async def get(self, model, key):
            return member

        async def scalar(self, stmt):
            return 0

        async def commit(self):
            commits.append(1)

    async def fake_get_or_load(key, loader):
        return [{
            "user_id": me_id, "username": "qa", "name": "QA",
            "points": 10, "study_days": 1, "rank": 1,
            "ranking_public": True,
        }]

    monkeypatch.setattr(
        ranking_svc.RANKING_CACHE, "get_or_load", fake_get_or_load
    )
    for _ in range(3):
        result = run(ranking_svc.period_ranking(
            FakeSession(), period="week", me_id=me_id, limit=100,
            now=NOW,
        ))
        assert result["me"]["points"] == 10
        assert result["me_extra"]["league"] == 1
    # Đọc xếp hạng lặp không ghi/commit DB khi league đã có.
    assert commits == []
