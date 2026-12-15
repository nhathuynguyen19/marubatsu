"""Regression: bỏ toast đồng bộ hiện hình sau reload (Chủ tịch 14:29 15/12/2026).

Exact-sequence: sync bị reload cắt ngang -> marker còn -> check() sau
reload tự đồng bộ tiếp NGẦM, không toast hiện hình (kể cả toast thành
công của lượt resume), chỉ aria-live ẩn cho trình đọc màn hình; lỗi
đồng bộ thật vẫn hiện toast role=alert.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SYNC = ROOT / "frontend/assets/sync-modal.js"
CI = ROOT / ".github/workflows/ci.yml"


def test_resume_sync_is_silent_visually_but_announced():
    sync = SYNC.read_text(encoding="utf-8")
    # Câu toast phiền đã bỏ hẳn khỏi code hiện hình.
    assert "Trang vừa tải lại nên lần đồng bộ trước chưa xong" not in sync
    # Nhánh resume: aria-live ẩn + push ngầm không notify hiện hình.
    resume = sync.split("getSyncResume(uid) && !syncInFlight")[1].split(
        'reason: "resumed-sync"'
    )[0]
    assert "announceSync(" in resume
    assert "pushNow({ notify: false, announceSuccess: true })" in resume
    assert "showToast(" not in resume
    # Vùng aria-live ẩn tồn tại, không phải toast hiện hình.
    assert 'liveRegion.id = "syncLiveRegion"' in sync
    assert "#syncLiveRegion{position:absolute;width:1px;height:1px" in sync
    assert 'liveRegion.setAttribute("aria-live", "polite")' in sync
    # Thành công của lượt resume chỉ announce ẩn, không toast.
    assert "else if (opts.announceSuccess) announceSync(" in sync
    # Lỗi thật vẫn hiện toast alert.
    assert 'showToast("Chưa đồng bộ được tiến độ, sẽ thử lại sau.", { error: true })' in sync
    assert 'opts.error ? "alert" : "status"' in sync


def test_sync_resume_silent_ci_wiring():
    assert "tests/test_sync_resume_no_visible_toast_regression.py" in CI.read_text(
        encoding="utf-8"
    )
