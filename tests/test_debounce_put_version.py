"""Regression hang doi dong bo duy nhat (Chu tich chot 13/12 21:37).

Thao tac hoc chi local + pending; chỉ nút Đồng bộ / timer 5 phut
moi sync (1 push gom progress+state, diem ranking luc do).
Khong version/PUT/grade moi thao tac, khong sync khi mo trang/
online/chuyen tab.
"""

from pathlib import Path

from fastapi.testclient import TestClient

from tests.world import seed_basic

ROOT = Path(__file__).resolve().parents[1]
STUDY = (ROOT / "frontend/src/content/study/index.html").read_text(
    encoding="utf-8")
LOOKUP = (ROOT / "frontend/src/content/lookup/index.html").read_text(
    encoding="utf-8")
AUTH = (ROOT / "frontend/assets/auth.js").read_text(encoding="utf-8")


def test_study_actions_local_queue_only():
    # Cham: local + client_event_id + pending, khong POST grade.
    post = STUDY.split("function postGrade(w, gradeLabel)", 1)[1].split(
        "function selectedLessonsLoaded()", 1)[0]
    # client_event_id nam trong module cham dung chung fsrs-grade.js
    # (modal mini Tra cuu 15/12/2026); postGrade chi goi applyToCache.
    assert "MarubatsuGrade.applyToCache" in post and "markPendingSync()" in post
    fsrs = (ROOT / "frontend/assets/fsrs-grade.js").read_text(encoding="utf-8")
    assert "client_event_id" in fsrs
    assert "authedApi" not in post and "isLoggedIn" not in post
    # PUT state: chi local + pending, khong PUT/flush/debounce.
    put = STUDY.split("function putStudyState()", 1)[1].split(
        "/* Chuẩn hóa", 1)[0]
    assert "markPendingSync()" in put and "authedApi" not in put
    assert "PUT_DEBOUNCE" not in STUDY and "flushPutStudyState" not in STUDY
    # Mo trang khong sync; timer 5 phut + nut sync la hai duong duy nhat.
    assert "AUTO_SYNC_MS = 300000" in STUDY
    assert "chỉ nút Đồng bộ / timer" in STUDY
    assert "hasPendingSync()" in STUDY.split("function autoSyncTick()",1)[1].split("function pushBeforeRestore",1)[0]


def test_version_only_on_sync():
    # Lookup chuyen tab khong goi version.
    assert "checkStalenessAndReload(now" not in LOOKUP
    assert "chuyen tab khong goi version" in LOOKUP
    # Auth: /__version chi khi opts.syncVersionCheck (duong sync).
    assert "if (!opts.syncVersionCheck) return Promise.resolve();" in AUTH
    assert "__marubatsuFreshCheckedAt" not in AUTH
    sync_modal = (ROOT / "frontend/assets/sync-modal.js").read_text(encoding="utf-8")
    # 4 duong sync: push thuong, push merge, slim, slim heal epoch
    # (heal cache tien do bi cat, 16/12) — deu kiem version.
    assert sync_modal.count("syncVersionCheck: true") == 4
    # Online retry (#430, giữ qua #630): chỉ đúng chủ/máy tin cậy,
    # có dòng chưa push; khách/khác tài khoản không tự push.
    assert 'addEventListener("online", retryOnOnline)' in sync_modal
    assert "ownerMismatch(uid)" in sync_modal
    assert "hasUnpushed()" in sync_modal
    assert "client_event_id: e.client_event_id" in sync_modal


def test_sync_version_cache_control_max_age_30():
    from app.main import app
    from app.routers import deps as deps_mod

    w = seed_basic()
    app.dependency_overrides[deps_mod.get_sync_service] = lambda: w.sync
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.get("/sync/version")
            assert r.status_code == 200, r.text
            assert r.headers.get("cache-control") == "public, max-age=30"
    finally:
        app.dependency_overrides.pop(deps_mod.get_sync_service, None)
