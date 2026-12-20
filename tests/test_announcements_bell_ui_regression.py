"""Regression chuong thong bao UI (Chu tich lenh code 21:07 15/12/2026).

Exact-sequence: huy hieu 3 -> mo danh sach con 3 (khong danh dau)
-> mo chi tiet con 2 -> quay lai -> danh dau tat ca mat huy hieu
-> reload giu -> Escape tra focus. Khach localStorage + gop dang
nhap + dang xuat khong lo, version moi chuong do, panel/dialog a11y,
Manager khong nut publish/Admin duyet, escape body/cta noi bo.
Hop dong API packet Backend muc 5; QA bang stub dung hop dong.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def read(rel):
    p = ROOT / rel
    assert p.exists(), f"missing {rel}"
    return p.read_text(encoding="utf-8")


HEADER = read("frontend/src/partials/header.html")
LANDING = read("frontend/src/partials/header-landing.html")
LAYOUT = read("frontend/src/layout.html")
LAYOUT_LANDING = read("frontend/src/layout-landing.html")
BELL = read("frontend/assets/announcements.js")
ADMIN_UI = read("frontend/assets/announcements-admin.js")
MGR = read("frontend/assets/manager-admin.js")
ADMIN_PAGE = read("frontend/src/content/admin/index.html")
GEN_SW = read("tools/gen-sw.py")
CI = read(".github/workflows/ci.yml")


def test_bell_in_header_order_and_landing_cta_rightmost():
    # App: Sang/Toi mobile -> Chuong -> Dang nhap/avatar.
    assert HEADER.index('id="themeToggleMobile"') < \
        HEADER.index('id="announcementBell"') < HEADER.index('id="authArea"')
    # Landing: Chuong truoc Dang nhap, CTA Hoc thu ngoai cung phai.
    assert LANDING.index('id="announcementBell"') < LANDING.index('id="authArea"') \
        < LANDING.index("Học thử")
    for src in (HEADER, LANDING):
        # A114: bell starts hidden; JS reveals it only after auth resolves.
        assert 'id="announcementBell" type="button" class="mb-bell-btn" hidden' in src
        assert 'aria-haspopup="dialog"' in src
        assert 'aria-controls="announcementPanel"' in src
        assert 'aria-expanded="false"' in src
        assert 'id="announcementBellBadge"' in src
        assert "Thông báo, không có thông báo chưa đọc" in src
    # Nut >=44px, radius pill 999 (rebase squircle sau).
    assert "width:44px;height:44px" in BELL.replace(" ", "")
    assert "border-radius:999px" in BELL.replace(" ", "")


def test_bell_loaded_every_layout_and_precached_not_content():
    for src in (LAYOUT, LAYOUT_LANDING):
        assert 'assets/announcements.js' in src
    assert "'assets/announcements.js'" in GEN_SW
    # SW khong precache/cache noi dung thong bao (is_read theo tai khoan).
    assert "url.pathname.indexOf('/announcements') === 0" in GEN_SW
    assert "test_announcements_bell_ui_regression.py" in CI


def test_badge_9plus_aria_live_and_read_rules():
    assert "display > 9 ? '9+'" in BELL
    assert "Thông báo, " in BELL and "thông báo chưa đọc" in BELL
    assert "setAttribute('aria-live', 'polite')" in BELL and "announcementLive" in BELL
    # Mo danh sach khong danh dau; chi tiet moi danh dau muc do.
    assert "Đánh dấu tất cả đã xem" in BELL
    assert "✓ Đã xem" in BELL
    for label in ("Tính năng mới", "Sửa lỗi", "Phiên bản"):
        assert label in BELL, label
    # Optimistic + rollback khi API loi.
    assert "rollback" in BELL.lower() or "hoàn lại" in BELL
    assert "/announcements/read-all" in BELL
    assert "'/read'" in BELL or '"/read"' in BELL or "/read'" in BELL


def test_panel_dialog_a11y_sizes_states():
    assert "setAttribute('role', 'dialog')" in BELL
    assert "setAttribute('aria-modal', 'true')" in BELL
    assert "88dvh" in BELL and "420px" in BELL
    assert "safe-area-inset-bottom" in BELL
    assert "prefers-reduced-motion" in BELL
    assert "Escape" in BELL and "Tab" in BELL
    assert "Chưa có thông báo nào" in BELL
    assert "Thử lại" in BELL and "skeleton" in BELL.lower()
    assert "Xem thêm" in BELL and "next_cursor" in BELL
    assert "Quay lại" in BELL


def test_guest_no_bell_no_announcement_calls_authenticated_unchanged():
    # A114 exact sequence: guest resolves -> bell stays hidden and every
    # announcement entry point returns before any API call; authenticated
    # resolves -> bell is revealed, panel/count/list paths remain.
    assert "bell.hidden = true" in BELL
    assert "bell.hidden = !user" in BELL
    assert ".mb-bell-btn[hidden]{display:none}" in BELL.replace(" ", "")
    for guard in (
        "function refreshCount() {\n    if (!user) return Promise.resolve();",
        "function loadList(append) {\n    if (!user) return Promise.resolve();",
        "function openPanel() {\n    if (!user) return;",
        "if (!user || unread === 0) return;",
        "function refreshForUser()",
    ):
        assert guard in BELL, guard
    assert "resolveUser().then(refreshForUser)" in BELL
    # Legacy guest read IDs still merge once after login, then key clears.
    assert "marubatsu-announcements-read-v1" in BELL
    assert "200" in BELL
    assert "/announcements/unread-count" in BELL
    assert "/announcements?limit=" in BELL
    assert "marubatsu-announcements-cache-v1:" in BELL
    assert "visibilitychange" in BELL
    assert "__marubatsuVersion" in BELL and "/__version" in BELL
    assert "marubatsu-announcements-version-seen-v1" in BELL
    assert "Math.max(" in BELL
    # No guest-facing announcement copy/path remains.
    assert "khách: nhớ trên máy này" not in BELL
    assert "Bạn đang là khách" not in BELL

def test_escape_body_and_internal_cta_only():
    # Body text thuan: gan textContent, khong innerHTML noi dung.
    assert "textContent" in BELL
    assert not re.search(r"innerHTML\s*=\s*[^'\"]*\+", BELL), \
        "innerHTML ghep noi dung dong"
    assert "isInternalPath" in BELL
    assert "charAt(0) === '/'" in BELL and "charAt(1) !== '/'" in BELL
    # Khong regex lookbehind (Safari iOS 15.8).
    assert "(?<" not in BELL and "(?<" not in ADMIN_UI


def test_admin_manager_announcements_permissions():
    # Tab Thong bao trong khu Manager/Admin da qua step-up.
    assert "{ id: 'announcements', label: 'Thông báo' }" in MGR
    assert "MarubatsuAnnouncementsAdmin" in MGR
    assert 'assets/announcements-admin.js' in ADMIN_PAGE
    for needle in ("/admin/announcements", "/preview", "/publish",
                   'data-ann-action="publish"', 'data-ann-action="hide"',
                   'data-ann-action="restore"', 'data-ann-action="discard"',
                   "/' + action", "revision", "409"):
        assert needle in ADMIN_UI, needle
    # Manager khong thay nut Dang/Duyet/An/Khoi phuc/Bo: render theo role.
    assert "role === 'admin'" in ADMIN_UI
    assert "Gửi chờ duyệt" in ADMIN_UI or "gửi Admin duyệt" in ADMIN_UI
    assert "Duyệt đăng" in ADMIN_UI and "Đăng ngay" in ADMIN_UI
    for label in ("Nháp", "Đã đăng", "Đã ẩn", "Đã bỏ",
                  "Nháp từ deploy", "Soạn tay"):
        assert label in ADMIN_UI, label
    # Gioi han ky tu + dem, khong cat im lang (khong maxlength).
    for limit in ("120", "280", "4000"):
        assert limit in ADMIN_UI, limit
    assert "maxlength" not in ADMIN_UI
    # Ly do bat buoc khi an/bo.
    assert "Lý do" in ADMIN_UI


def test_admin_ui_matches_backend_contract_exact_sequence():
    """QA tich hop that 15/12/2026 (origin/dev 439a4576): ba lech field
    UI gia dinh vs API Backend that gay loi, regression do truoc sua.
    Trinh tu: Manager soan -> Gui cho duyet phai goi POST .../submit
    (Backend dat submitted_at; chi luu nhap thi Admin khong biet nhap
    da gui) -> preview phai GET .../preview (Backend chi GET, POST
    tra 405, UI roi ve ban tai may) -> danh sach Admin hien nguoi soan
    tu field creator_name cua Backend (khong phai created_by_name)."""
    assert "/submit" in ADMIN_UI
    assert "'/preview'" in ADMIN_UI or '"/preview"' in ADMIN_UI \
        or "/preview'" in ADMIN_UI
    # Preview khong duoc POST (Backend GET-only).
    assert not re.search(
        r"/preview',\s*\{\s*method:\s*'POST'", ADMIN_UI)
    assert "creator_name" in ADMIN_UI
