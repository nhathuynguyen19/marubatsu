"""Test router bước 3 kế hoạch cache server — write-through qua API +
POST /admin/cache/reload + tái kiểm tra ngay sau ghi.

Quy tắc thứ tự test (bài học 11/12): file này PHẢI xếp sau
tests/test_integration_postgres.py theo tên (test_routers_* >
test_integration_*) vì fixture dùng TestClient với app thật — xem
ghi chú đầu tests/test_routers_cache_step2.py.

Ghi qua API → version nhích ngay (không chờ 60s) + delta có dòng
mới; reload endpoint trả đúng số dòng + version; ghi của user
(custom word riêng) không đụng cache chung.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.models import CustomWord
from app.services.auth import AccessClaims
from tests.test_catalog_cache import _seed_rich
from tests.test_catalog_cache_step2 import _services_with_cache
from tests.test_routers import (
    _MgmtSessionStub,
    _app,
    _deps,
    _make_user,
    _token,
)
from tests.world import run, utc


@pytest.fixture
def step3_client():
    """TestClient với service đã nối RAM cache (preload từ World) +
    get_word_service là World word service — hook write-through ở
    router dùng catalog RAM. require_admin ghi đè trả claims admin
    mặc định (test 403 gỡ ghi đè để chạy require_admin thật)."""
    w, _ = _seed_rich()
    cache, catalog_ram, sync_ram = _services_with_cache(w)
    user = _make_user(w, "user@example.com")
    admin = _make_user(w, "admin@example.com", role="admin")
    _app().dependency_overrides[_deps().get_auth_service] = lambda: w.auth
    _app().dependency_overrides[_deps().get_catalog_service] = (
        lambda: catalog_ram
    )
    _app().dependency_overrides[_deps().get_sync_service] = (
        lambda: sync_ram
    )
    _app().dependency_overrides[_deps().get_word_service] = (
        lambda: w.words_svc
    )
    _app().dependency_overrides[_deps().get_grading_service] = (
        lambda: w.grading
    )
    _app().dependency_overrides[_deps().get_study_state_service] = (
        lambda: w.study_state
    )
    holder = {"user": user}

    async def _current_user():
        return holder["user"]

    async def _admin_claims():
        return AccessClaims(
            user_id=admin.id,
            roles=["admin"],
            issued_at=utc(2026, 12, 1),
            expires_at=utc(2027, 1, 1),
        )

    _app().dependency_overrides[_deps().get_current_user] = _current_user
    _app().dependency_overrides[
        _deps().get_current_user_fresh
    ] = _current_user
    from app.db import get_session as _get_session
    _app().dependency_overrides[_get_session] = (
        lambda: _MgmtSessionStub(holder)
    )
    _app().dependency_overrides[_deps().require_admin] = _admin_claims
    with TestClient(_app(), raise_server_exceptions=False) as c:
        c.cookies.set("marubatsu_management_session", "test-session")
        c.world = w
        c.cache = cache
        c.catalog = catalog_ram
        c.user = user
        c.admin = admin

        def as_user(u):
            holder["user"] = u
            c.headers.update({"Authorization": f"Bearer {_token(u)}"})

        c.as_user = as_user
        as_user(user)
        yield c
    _app().dependency_overrides.clear()


def _versions(client):
    """8 nhóm version từ GET /sync/version — nhóm nằm ở top-level
    (SyncVersionOut), không bọc trong key "versions"."""
    r = client.get("/sync/version")
    assert r.status_code == 200, r.text
    return r.json()


def _delta_words(client, since="2026-12-02T00:00:00Z"):
    r = client.get("/catalog/delta", params={"since": since})
    assert r.status_code == 200, r.text
    return r.json()


# -- POST /admin/cache/reload ----------------------------------------------


def test_admin_cache_reload_returns_counts_and_versions(step3_client):
    client = step3_client
    w = client.world
    # Thay đổi ngoài app (seed tay) — reload phải bắt được.
    new_word = w.word(w.lesson_a1_l1, "あたらしい", "あたらしい", "mới")
    r = client.post("/admin/cache/reload")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["counts"]["words"] == 3
    assert body["counts"]["courses"] == 3
    assert body["versions"]["words"]["count"] == 3
    assert body["versions"]["courses"]["count"] == 3
    assert body["catalog_version"]
    assert body["total_seconds"] >= 0
    full = client.get("/catalog/full")
    assert full.status_code == 200, full.text
    assert str(new_word.id) in {
        row["id"] for row in full.json()["words"]
    }


def test_admin_cache_reload_forbidden_for_user(step3_client):
    client = step3_client
    # Gỡ ghi đè require_admin → chạy require_admin thật với JWT user
    # thường (role user) → 403.
    del _app().dependency_overrides[_deps().require_admin]
    r = client.post("/admin/cache/reload")
    assert r.status_code == 403, r.text


def test_admin_cache_reload_unauthenticated_401(step3_client):
    client = step3_client
    del _app().dependency_overrides[_deps().require_admin]
    del client.headers["Authorization"]
    r = client.post("/admin/cache/reload")
    assert r.status_code == 401, r.text


# -- Ghi Kho qua API → RAM ngay ---------------------------------------------


def test_patch_kho_word_updates_ram_immediately(step3_client):
    client = step3_client
    w = client.world
    old = _versions(client)["words"]
    r = client.patch(
        f"/kho/words/{w.w_akarui.id}",
        json={
            "written_form": "あかるい",
            "reading": "あかるい",
            "meaning": "sáng (sửa qua API)",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["meaning"] == "sáng (sửa qua API)"
    # Version nhích ngay — không chờ 60s.
    new = _versions(client)["words"]
    assert new["version"] > old["version"]
    assert new["count"] == 2
    # Delta có dòng mới với nghĩa mới; /catalog/full thấy ngay.
    delta = _delta_words(client)
    changed = [row for row in delta["words"] if row["id"] == str(w.w_akarui.id)]
    assert len(changed) == 1
    assert changed[0]["meaning"] == "sáng (sửa qua API)"
    full = client.get("/catalog/full")
    assert full.status_code == 200, full.text
    row = [
        row
        for row in full.json()["words"]
        if row["id"] == str(w.w_akarui.id)
    ][0]
    assert row["meaning"] == "sáng (sửa qua API)"


def test_soft_delete_then_restore_via_api(step3_client):
    client = step3_client
    w = client.world
    r = client.post(f"/kho/words/{w.w_akarui.id}/soft-delete")
    assert r.status_code == 200, r.text
    full = client.get("/catalog/full")
    assert str(w.w_akarui.id) not in {
        row["id"] for row in full.json()["words"]
    }
    delta = _delta_words(client)
    assert str(w.w_akarui.id) in delta["deleted_word_ids"]
    assert _versions(client)["words"]["count"] == 1
    r = client.post(f"/kho/words/{w.w_akarui.id}/restore")
    assert r.status_code == 200, r.text
    full = client.get("/catalog/full")
    assert str(w.w_akarui.id) in {
        row["id"] for row in full.json()["words"]
    }
    assert _versions(client)["words"]["count"] == 2


def test_hard_delete_via_api_tombstone_in_delta(step3_client):
    client = step3_client
    w = client.world
    r = client.delete(f"/kho/words/{w.w_akarui.id}")
    assert r.status_code == 204, r.text
    full = client.get("/catalog/full")
    assert str(w.w_akarui.id) not in {
        row["id"] for row in full.json()["words"]
    }
    # Tombstone RAM: delta trả id xóa hẳn trong deleted_word_ids.
    delta = _delta_words(client)
    assert str(w.w_akarui.id) in delta["deleted_word_ids"]
    # Occurrences của từ cũng biến khỏi delta/full.
    assert _versions(client)["words"]["count"] == 1
    assert _versions(client)["occurrences"]["count"] == 1


def test_remove_origin_elected_via_api(step3_client):
    client = step3_client
    w = client.world
    r = client.post(f"/kho/words/{w.w_akarui.id}/remove-origin")
    assert r.status_code == 200, r.text
    assert r.json()["kind"] == "elected"
    assert r.json()["new_lesson_id"] == str(w.lesson_a1_l2.id)
    full = client.get("/catalog/full")
    row = [
        row
        for row in full.json()["words"]
        if row["id"] == str(w.w_akarui.id)
    ][0]
    assert row["lesson_id"] == str(w.lesson_a1_l2.id)
    # Occurrence gốc (L1) bị gỡ khỏi RAM; link L2 còn.
    delta = _delta_words(client)
    occ_pairs = {
        (row["lesson_id"], row["word_id"])
        for row in delta["occurrences"]
    }
    assert (str(w.lesson_a1_l1.id), str(w.w_akarui.id)) not in occ_pairs
    assert (str(w.lesson_a1_l2.id), str(w.w_akarui.id)) in occ_pairs


def test_remove_origin_deleted_via_api(step3_client):
    client = step3_client
    w = client.world
    r = client.post(f"/kho/words/{w.w_takai.id}/remove-origin")
    assert r.status_code == 200, r.text
    assert r.json()["kind"] == "deleted"
    full = client.get("/catalog/full")
    assert str(w.w_takai.id) not in {
        row["id"] for row in full.json()["words"]
    }
    delta = _delta_words(client)
    assert str(w.w_takai.id) in delta["deleted_word_ids"]


def test_convert_matching_inserts_occurrence_in_ram(step3_client):
    client = step3_client
    w = client.world
    # Từ tự tạo trùng cặp 高い/たかい ở bài L1, chưa phải link
    # (chèn thẳng vào store — tạo qua API sẽ thành link ngay).
    custom = CustomWord(
        user_id=client.user.id,
        lesson_id=w.lesson_a1_l1.id,
        written_form="高い",
        reading="たかい",
        meaning="cao",
    )
    run(w.custom_words.add(custom))
    old_count = _versions(client)["occurrences"]["count"]
    r = client.post(f"/kho/words/{w.w_takai.id}/convert-matching")
    assert r.status_code == 200, r.text
    assert len(r.json()) == 1
    assert r.json()[0]["kind"] == "linked"
    assert _versions(client)["occurrences"]["count"] == old_count + 1
    delta = _delta_words(client)
    assert (str(w.lesson_a1_l1.id), str(w.w_takai.id)) in {
        (row["lesson_id"], row["word_id"])
        for row in delta["occurrences"]
    }


# -- Nối link qua /custom-words ----------------------------------------------


def test_admin_custom_word_link_inserts_occurrence_in_ram(step3_client):
    client = step3_client
    w = client.world
    # Admin thêm từ trùng Kho ở bài KHÁC (b) → link chung, chèn
    # occurrence mới ở bài đó.
    client.as_user(client.admin)
    old_count = _versions(client)["occurrences"]["count"]
    r = client.post(
        "/custom-words",
        json={
            "lesson_id": str(w.lesson_a1_l1.id),
            "written_form": "高い",
            "reading": "たかい",
            "meaning": "cao",
        },
    )
    assert r.status_code in (200, 201), r.text
    assert r.json()["kind"] == "linked"
    assert _versions(client)["occurrences"]["count"] == old_count + 1
    delta = _delta_words(client)
    assert (str(w.lesson_a1_l1.id), str(w.w_takai.id)) in {
        (row["lesson_id"], row["word_id"])
        for row in delta["occurrences"]
    }


def test_user_custom_word_link_does_not_touch_shared_cache(step3_client):
    client = step3_client
    w = client.world
    # User thêm từ trùng Kho ở bài khác (b) → link RIÊNG (A), không
    # chèn occurrence chung — cache chung không đổi.
    old = _versions(client)
    r = client.post(
        "/custom-words",
        json={
            "lesson_id": str(w.lesson_a1_l1.id),
            "written_form": "高い",
            "reading": "たかい",
            "meaning": "cao",
        },
    )
    assert r.status_code in (200, 201), r.text
    assert r.json()["kind"] == "linked"
    new = _versions(client)
    assert new["occurrences"] == old["occurrences"]
    assert new["words"] == old["words"]


# -- Kiến thức nền qua API ----------------------------------------------------


def test_foundations_crud_updates_ram(step3_client):
    client = step3_client
    old = _versions(client)["foundations"]
    assert old["count"] == 1
    r = client.post(
        "/kho/foundations",
        json={"topic": "thể て", "content": "động từ thể て"},
    )
    assert r.status_code == 201, r.text
    foundation_id = r.json()["id"]
    new = _versions(client)["foundations"]
    assert new["count"] == 2
    assert new["version"] > old["version"]
    r = client.patch(
        f"/kho/foundations/{foundation_id}",
        json={"content": "sửa qua API"},
    )
    assert r.status_code == 200, r.text
    assert _versions(client)["foundations"]["version"] > new["version"]
    r = client.delete(f"/kho/foundations/{foundation_id}")
    assert r.status_code == 200, r.text
    assert _versions(client)["foundations"]["count"] == 1
