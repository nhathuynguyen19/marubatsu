"""Regression Ranking hiện sẵn, không GET ngầm (Chủ tịch chốt 13/12).

HTML/DOM dựng sẵn lúc rảnh nhưng không chạy script/GET dữ liệu;
dữ liệu cũ (snapshot đúng tài khoản) hiện ngay khi load trang;
chỉ GET khi load trang Ranking và khi bấm Tải lại.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHELL = (ROOT / "frontend/assets/tab-shell.js").read_text(encoding="utf-8")
SRC = (ROOT / "frontend/src/content/ranking/index.html").read_text(
    encoding="utf-8")
AUTH = (ROOT / "frontend/assets/auth.js").read_text(encoding="utf-8")


def test_dom_prebuilt_idle_without_running_script_or_data_get():
    assert "requestIdleCallback" in SHELL
    assert "['/ranking', '/lookup'].forEach(prefetchView)" in SHELL
    assert "saveData" in SHELL and "2g" in SHELL
    prefetch = SHELL.split("function prefetchView", 1)[1].split(
        "function schedulePrefetch", 1)[0]
    # Dựng DOM chỉ đọc HTML tĩnh qua fetchContentHtml (Cache API trước,
    # dedupe hover/click); URL content-only nằm trong hàm dùng chung.
    assert "fetchContentHtml(path)" in prefetch
    assert "/content-only/" in SHELL
    assert "executeScripts" not in prefetch
    assert "/ranking/data" not in prefetch
    # Bấm tab dùng fragment dựng sẵn, lúc đó mới chạy script (activate).
    assert "if (prebuilt[path])" in SHELL
    assert "activate(path, fragReady, seq)" in SHELL


def test_snapshot_account_scoped_and_cleared_on_logout():
    assert "marubatsu-ranking-snapshot-v1" in SRC
    assert "sessionStorage" in SRC
    assert "snap.owner !== owner" in SRC
    assert "sessionStorage.removeItem(SNAP_KEY)" in SRC
    # Đăng xuất xóa snapshot, tài khoản sau không thấy me người trước.
    assert "sessionStorage.removeItem('marubatsu-ranking-snapshot-v1')" in AUTH


def test_old_data_renders_immediately_skeleton_otherwise():
    assert "var snap0 = readSnapshot();" in SRC
    assert "CACHE = snap0.data;" in SRC
    assert "applyPeriod(PERIOD);" in SRC
    assert "renderSkeleton" in SRC and "rk-skeleton" in SRC


def test_get_only_on_page_load_and_reload_no_background():
    # Đúng một đường GET period=all; không view-shown/poll refresh.
    assert SRC.count("/ranking/data?limit=100&period=all") == 1
    assert "marubatsu:view-shown" not in SRC
    assert "setInterval" not in SRC.split("function loadAll", 1)[0].split(
        "function armCooldown", 1)[0]
    # loadAll chỉ gọi lúc khởi tạo trang + nút Tải lại.
    assert SRC.count("loadAll();") == 2
    assert "reloadEl.addEventListener('click'" in SRC
