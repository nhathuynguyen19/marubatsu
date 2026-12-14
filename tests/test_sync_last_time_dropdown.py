"""Moc Dong bo lan cuoi dropdown cap nhat ngay sau moi duong dong bo.

Chu tich 09:25 13/12: dong bo tu dong nen xong cung phai cap nhat
"Đồng bộ lần cuối" o dropdown profile, khong can reload.
Truoc day chi nut Dong bo thu cong trong auth.js ghi moc.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYNC = (ROOT / "frontend/assets/sync-modal.js").read_text(encoding="utf-8")
AUTH = (ROOT / "frontend/assets/auth.js").read_text(encoding="utf-8")


def test_mark_last_sync_writes_key_and_emits():
    assert 'LAST_SYNC_KEY = "marubatsu-last-sync-at"' in SYNC
    assert "function markLastSync()" in SYNC
    assert 'emit("marubatsu:last-sync"' in SYNC


def test_all_sync_success_paths_mark():
    # modal merge + may tin cay tu dong + pushNow thanh cong
    # (15/12: push rong di cung duong slim pull nen khong con nhanh rieng)
    assert SYNC.count("markLastSync();") == 3
    assert '"trusted-auto-sync"' in SYNC


def test_dropdown_listens_and_refreshes_on_open():
    assert "function refreshSyncStatus()" in AUTH
    assert "addEventListener('marubatsu:last-sync', refreshSyncStatus)" in AUTH
    assert "function openMenu() {\n        refreshSyncStatus();" in AUTH
