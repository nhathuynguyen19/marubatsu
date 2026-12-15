"""Regression #362: mo Hoc khong ban request trung auth/sync/state.

Memo auth/me 60s + memo sync check 30s da co tren main; phan con thieu
la cong bo GET /study/states/study rieng khi da co state local dung
duoc (full restore da chua study_states), chua co state local van goi
som, /sync/full loi (khong phai 401) thi goi state 1 lan lam fallback.
Tach file rieng de CI main khong keo assert cu cua test_study_front.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
]


def _texts():
    return [(f, f.read_text(encoding="utf-8")) for f in FILES]


def test_study_open_request_dedupe_auth_sync_state():
    """Mo Hoc da dang nhap khong ban request trung:
    auth.js check modal truoc, Study check lai ngay sau phai dung lai
    full da tai (memo 30s theo uid + fingerprint local; loi khong
    memo; syncNow thu cong force kiem tuoi). Reload trong 60s dung
    cache /auth/me, khong revalidate nen moi document. Da co state
    local thi bo /study/states/study rieng vi /sync/full restore da
    chua study_states; chua co state local van goi som, full loi thi
    goi state lam fallback. SW bump de shell cu khong giu asset cu."""
    sync_modal = (ROOT / "frontend/assets/sync-modal.js").read_text(encoding="utf-8")
    assert "var CHECK_MEMO_MS = 30000;" in sync_modal
    assert "function checkFingerprint(uid)" in sync_modal
    for key in ("GRADE_CACHE_KEY", "STATE_CACHE_KEY", "GRADE_CACHE_OWNER_KEY",
                "SYNC_CHOICE_KEY_PREFIX + uid", "SYNC_PENDING_KEY_PREFIX + uid"):
        assert key in sync_modal[sync_modal.index("function checkFingerprint(uid)"):], key
    assert "function check(opts)" in sync_modal
    assert "!opts.force && lastCheckMemo" in sync_modal
    assert "Date.now() - lastCheckMemo.at < CHECK_MEMO_MS" in sync_modal
    assert "lastCheckMemo.fingerprint === checkFingerprint(uid)" in sync_modal
    assert "checkUid && r && !r.fullFailed" in sync_modal
    assert 'r.reason !== "error" && r.reason !== "no-full"' in sync_modal
    assert "return check({ force: true })" in sync_modal

    auth = (ROOT / "frontend/assets/auth.js").read_text(encoding="utf-8")
    assert "var KEY_ME_VALIDATED_AT = 'marubatsu-me-validated-at-v1';" in auth
    assert "var ME_REVALIDATE_MS = 60000;" in auth
    assert "Date.now() - readMeValidatedAt() >= ME_REVALIDATE_MS" in auth
    assert "markMeRevalidateAttempt();" in auth
    clear = auth[auth.index("function clearMeCache()"):]
    clear = clear[:clear.index("function invalidateMe()")]
    assert "localStorage.removeItem(KEY_ME_VALIDATED_AT)" in clear

    for f, s in _texts():
        assert "var studyStateBackgroundRequested = false;" in s, f
        assert "function fetchStudyStateBackground(warmP, force)" in s, f
        assert "if (!force && localTarget && (localTarget.lesson_id || localTarget.queue_empty))" in s, f
        assert "studyStateBackgroundRequested = true;" in s, f
        assert "fetchStudyStateBackground(Promise.resolve(true), true);" in s, f
        assert "fullUnavailable && !studyStateBackgroundRequested" in s, f
    gen_sw = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
    assert "CACHE = 'marubatsu-__BUILD__'" in gen_sw
