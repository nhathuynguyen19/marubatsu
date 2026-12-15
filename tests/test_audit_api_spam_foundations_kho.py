"""Audit API spam đợt 7 — foundations/kho grammar/words Admin
(Chủ tịch 22:12 15/12/2026).

Exact-sequence các đường lọt sau đợt 0-6:
- Ghi Kho trực tiếp (foundations/grammar/words) chỉ giới hạn chung
  50/phút/IP, không trần theo Admin; mỗi ghi kèm audit + tái kiểm
  cache + edited_at churn đẩy delta cho mọi client.
- PATCH cùng giá trị vẫn bump edited_at (foundation/grammar/word),
  restore từ đang hiện vẫn bump + quét convert-matching toàn bộ
  custom_words.
- Tạo foundation/grammar trùng hệt (double-click/retry) tạo dòng
  mới mỗi lần.
- _convert_matching quét mọi custom_words theo trang 500;
  _hard_delete_impact quét mọi study_states; kiểm slug foundation
  quét list_foundations 2 lần (sống + xóa mềm) mỗi ghi có slug.
Không spam production: World/fakes + TestClient fake service.
"""

from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from tests.world import run, seed_basic

NOW = datetime.now(timezone.utc)


def _fake_jwt(user_id):
    payload = base64.urlsafe_b64encode(
        json.dumps({"sub": str(user_id)}).encode()
    ).decode().rstrip("=")
    return f"eyJhbGciOiJIUzI1NiJ9.{payload}.sig"


class FakeSession:
    def __init__(self):
        self.added = []
        self.commits = 0
        self.info = {}

    def add(self, row):
        self.added.append(row)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        pass

    @property
    def audits(self):
        return [r for r in self.added
                if type(r).__name__ == "AdminAuditLog"]


def test_kho_write_rate_limited_per_admin():
    from fastapi.testclient import TestClient

    from app.db import get_session
    from app.main import app
    from app.routers import deps as deps_mod
    from app.services.auth import AccessClaims

    admin = SimpleNamespace(id=uuid.uuid4())
    calls = []

    class FakeCatalog:
        async def create_foundation(self, **kw):
            calls.append(1)
            return SimpleNamespace(
                id=uuid.uuid4(), topic=kw.get("topic"),
                group_name=None, slug=None, summary=None, tags=[],
                level=None, sort_order=0, search_keywords=None,
                content=kw.get("content"), example=None,
                is_deleted=False, edited_at=NOW)

        async def sync_cache_after_write(self, **kw):
            pass

    async def _claims():
        return AccessClaims(
            user_id=admin.id, roles=["admin"], issued_at=NOW,
            expires_at=NOW + timedelta(days=1))

    app.dependency_overrides[deps_mod.require_admin] = _claims
    app.dependency_overrides[deps_mod.get_catalog_service] = (
        lambda: FakeCatalog())
    app.dependency_overrides[get_session] = lambda: FakeSession()
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            headers = {
                "Authorization": f"Bearer {_fake_jwt(admin.id)}"}
            body = {"topic": "t", "content": "c"}
            for _ in range(120):
                r = client.post("/kho/foundations", json=body,
                                headers=headers)
                assert r.status_code == 201, r.text
            r = client.post("/kho/foundations", json=body,
                            headers=headers)
            assert r.status_code == 429, r.text
            assert r.json()["code"] == "rate_limited"
            assert len(calls) == 120
    finally:
        app.dependency_overrides.clear()


def test_foundation_update_same_values_noop():
    w = seed_basic()
    f = w.foundation()
    f.edited_at = NOW - timedelta(days=1)
    row = run(w.catalog.update_foundation(
        foundation_id=f.id, is_admin=True,
        topic=f.topic, content=f.content))
    assert row.edited_at == NOW - timedelta(days=1)
    # Đổi thật vẫn bump edited_at.
    row = run(w.catalog.update_foundation(
        foundation_id=f.id, is_admin=True, topic="chủ đề mới"))
    assert row.edited_at > NOW - timedelta(days=1)


def test_foundation_create_exact_duplicate_deduped():
    w = seed_basic()
    body = {"topic": "nhóm động từ", "content": "nội dung",
            "example": "食べる", "slug": "nhom-dong-tu"}
    first = run(w.catalog.create_foundation(is_admin=True, **body))
    again = run(w.catalog.create_foundation(is_admin=True, **body))
    assert again.id == first.id
    items, total = run(w.catalog.list_foundations(limit=10000))
    assert total == 1
    # Slug trùng nhưng nội dung khác vẫn bị chặn như cũ.
    from app.services.errors import ValidationError
    with pytest.raises(ValidationError):
        run(w.catalog.create_foundation(
            is_admin=True, **{**body, "content": "khác"}))


def test_grammar_update_same_values_noop_and_create_dedupe():
    w = seed_basic()
    body = {"lesson_id": w.lesson_a1_l1.id, "title": "〜たい",
            "pattern": "Vたい", "usage": "muốn làm",
            "examples": []}
    first = run(w.catalog.create_grammar_point(**body))
    again = run(w.catalog.create_grammar_point(**body))
    assert again.id == first.id
    first.edited_at = NOW - timedelta(days=1)
    row = run(w.catalog.update_grammar_point(
        first.id, title="〜たい", pattern="Vたい",
        usage="muốn làm"))
    assert row.edited_at == NOW - timedelta(days=1)
    row = run(w.catalog.update_grammar_point(
        first.id, title="〜たいです"))
    assert row.edited_at > NOW - timedelta(days=1)


def test_kho_word_update_same_values_no_edited_bump():
    w = seed_basic()
    word = w.w_akarui
    word.edited_at = NOW - timedelta(days=1)
    row = run(w.words_svc.update_kho_word(
        word_id=word.id, written_form=word.written_form,
        reading=word.reading, meaning=word.meaning,
        is_admin=True))
    assert row.edited_at == NOW - timedelta(days=1)
    row = run(w.words_svc.update_kho_word(
        word_id=word.id, written_form=word.written_form,
        reading=word.reading, meaning="nghĩa mới", is_admin=True))
    assert row.edited_at > NOW - timedelta(days=1)


def test_restore_alive_word_true_noop():
    w = seed_basic()
    word = w.w_akarui
    word.edited_at = NOW - timedelta(days=1)
    # Custom trùng cặp chưa link: restore đang hiện là no-op thật
    # (comment ma trận quan hệ), không quét convert, không bump.
    custom = w.custom_word(uuid.uuid4(), w.lesson_a1_l1,
                           word.written_form, word.reading)
    row = run(w.words_svc.restore_word(
        word_id=word.id, is_admin=True))
    assert row.edited_at == NOW - timedelta(days=1)
    assert custom.word_id is None


def test_convert_matching_uses_pair_query_not_full_scan():
    w = seed_basic()
    word = w.w_akarui
    user_id = uuid.uuid4()
    match = w.custom_word(user_id, w.lesson_a1_l1,
                          word.written_form, word.reading)
    for i in range(5):
        w.custom_word(uuid.uuid4(), w.lesson_a1_l1,
                      f"Từ{i}", f"よみ{i}")
    list_calls = []
    orig_list = w.custom_words.list

    async def counting_list(*a, **kw):
        list_calls.append(1)
        return await orig_list(*a, **kw)

    w.custom_words.list = counting_list
    results = run(w.words_svc.convert_custom_words_matching_kho_word(
        word_id=word.id, is_admin=True))
    assert [r.kind for r in results] == ["linked"]
    # Convert thành link occurrence + xóa dòng custom (Đ18).
    assert run(w.custom_words.get_by_id(match.id)) is None
    assert list_calls == []


def test_hard_delete_impact_no_full_state_scan():
    w = seed_basic()
    word = w.w_akarui
    w.put_study_state(uuid.uuid4(), "study",
                      current_word_id=word.id)
    w.put_study_state(uuid.uuid4(), "study",
                      checkpoint={"id": str(word.id)})
    w.put_study_state(uuid.uuid4(), "study")
    list_calls = []
    orig_list = w.study_states.list

    async def counting_list(*a, **kw):
        list_calls.append(1)
        return await orig_list(*a, **kw)

    w.study_states.list = counting_list
    impact = run(w.words_svc.preview_hard_delete_word(
        word_id=word.id, is_admin=True))
    assert impact.study_states == 1
    assert impact.checkpoint_states == 1
    assert list_calls == []
