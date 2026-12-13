"""Regression gop dong bo ngam giam request (Chu tich duyet 13/12).

PUT vi tri debounce 3s/max-wait 5s + flush an tab/roi view/pagehide/
online; version mot moc throttle chung (offline-data + lookup) +
Cache-Control max-age=30; auth /__version truoc mutation throttle 60s.
POST grade giu ngay, khong debounce.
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


def test_put_debounce_trailing_max_wait_flush():
    assert "PUT_DEBOUNCE_MS = 3000" in STUDY
    assert "PUT_MAX_WAIT_MS = 5000" in STUDY
    # putStudyState chi hen lich, khong PUT thang nhu truoc.
    sched = STUDY.split("function putStudyState()", 1)[1].split(
        "/* Flush snapshot", 1)[0]
    assert "setTimeout" in sched and "flushPutStudyState(false)" in sched
    assert "authedApi" not in sched
    # Flush dung cac diem roi trang.
    assert 'document.addEventListener("visibilitychange"' in STUDY
    assert 'window.addEventListener("pagehide"' in STUDY
    assert 'window.addEventListener("online"' in STUDY
    assert 'view !== "/study"' in STUDY
    assert "opts.keepalive = true" in STUDY


def test_put_cross_account_and_sync_push_drop():
    # Pending gan chu; doi tai khoan thi bo, khong day state nguoi truoc.
    assert "pendingPutOwner = putOwnerKey()" in STUDY
    assert "putOwnerKey() !== pendingPutOwner" in STUDY
    # Sync push da mang state: bo pending, khong PUT trung.
    assert "state da di kem /sync/push" in STUDY
    # Grade giu ngay: postGrade van goi API thang, khong qua debounce.
    assert "grade-word" in STUDY


def test_version_shared_throttle_lookup():
    # Lookup dung chung moc marubatsu-version-checked-at, bo cache-buster.
    assert "marubatsu-version-checked-at" in LOOKUP
    assert "checkStalenessAndReload(now - versionAt < 60000)" in LOOKUP
    assert "/sync/version?_t=" not in LOOKUP
    # Auth: /__version truoc mutation throttle 60s + keepalive passthrough.
    assert "__marubatsuFreshCheckedAt" in AUTH
    assert "opts.skipFreshCheck" in AUTH
    assert "keepalive: !!opts.keepalive" in AUTH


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
