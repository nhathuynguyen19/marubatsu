"""Regression: moi thong bao tu hien co nut X, vien thuoc 1 hang gon.

Chu tich duyet mock 20:30 15/12/2026 + bo sung: vien thuoc neu noi
dung 1 hang thi thap/gon dep; X vung cham 44x44 nhung khong lam phinh
chieu cao thi giac; thong bao dai man nho nhieu hang chap nhan; rut
ngan cau dai vua du thong tin. X chi an thong bao, khong huy dong
bo/tai du lieu, khong xoa du lieu, loi giu Thu lai + role alert,
khong cuop focus, Escape trong thong bao dong va tra focus.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def read(rel):
    p = ROOT / rel
    assert p.exists(), f"missing {rel}"
    return p.read_text(encoding="utf-8")


HELPER = read("frontend/assets/notify-dismiss.js")
LAYOUT = read("frontend/assets/layout.js")
SYNC = read("frontend/assets/sync-modal.js")
SW = read("frontend/assets/sw-register.js")
AUTH = read("frontend/assets/auth.js")
KANJI = read("frontend/assets/kanji-modal.js")
STUDY = read("frontend/src/content/study/index.html")
LOOKUP = read("frontend/src/content/lookup/index.html")
ADD = read("frontend/src/content/add-words/index.html")
ADMIN = read("frontend/src/content/admin/index.html")
FEEDBACK = read("frontend/src/partials/feedback-modal.html")
GEN_SW = read("tools/gen-sw.py")
CI = read(".github/workflows/ci.yml")


def rule(src, selector):
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", src)
    assert m, f"missing CSS rule {selector}"
    return m.group(1)


def test_helper_loaded_every_layout_and_precached():
    for rel in ("frontend/src/layout.html", "frontend/src/layout-landing.html",
                "frontend/src/layout-standalone.html"):
        src = read(rel)
        assert 'assets/notify-dismiss.js' in src, rel
    # Helper nap truoc layout/sw de cac toast dung duoc ngay.
    assert read("frontend/src/layout.html").index("notify-dismiss.js") < \
        read("frontend/src/layout.html").index("assets/layout.js")
    assert "'assets/notify-dismiss.js'" in GEN_SW
    assert "test_toast_dismiss_x_compact_pill_regression.py" in CI


def test_compact_pill_x_44_without_inflating_visual_height():
    pill = rule(HELPER, ".mb-notify-pill")
    # Vien thuoc 1 hang thap/gon: cao thi giac <= 38px.
    m = re.search(r"min-height\s*:\s*(\d+)px", pill)
    assert m and int(m.group(1)) <= 38, pill
    assert "border-radius:999px" in pill.replace(" ", "")
    assert "padding:5px 46px 5px 14px" in pill
    x = rule(HELPER, ".mb-notify-x")
    assert "width:44px" in x.replace(" ", "")
    assert "height:44px" in x.replace(" ", "")
    # X can giua tuyet doi, tran 4px tren/duoi vien thuoc 36px thay vi
    # day chieu cao pill len 44px.
    assert "position:absolute" in x.replace(" ", "")
    assert "top:50%" in x.replace(" ", "")
    assert "translateY(-50%)" in x
    # Icon/vong hover nho hon vung cham.
    assert ".mb-notify-x::before" in HELPER
    assert "width:30px" in HELPER and "height:30px" in HELPER
    # Nhieu hang tren man nho: chu duoc xuong hang, khong nowrap cat.
    assert "overflow-wrap:anywhere" in pill.replace(" ", "")
    assert "white-space:nowrap" not in pill
    # Pill/box khong duoc de position:fixed cua toast (X absolute van
    # can theo toast fixed; chi phan tu tinh moi them relative).
    assert "position:relative" not in pill
    assert ".mb-notify-pill:not(.fixed):not(.absolute)" in HELPER
    assert "el.classList.contains('mb-notify-pill')" in HELPER


def test_helper_dismiss_focus_escape_and_reshow_on_new_text():
    for marker in (
        "MarubatsuNotify",
        "data-notify-dismissible",
        "mb-notify-x",
        "Đóng thông báo",
        "Escape",
        "returnFocus",
        "MutationObserver",
        "data-notify-dismissed-text",
        "aria-live",
    ):
        assert marker in HELPER, marker
    # Khong cuop focus khi thong bao xuat hien: helper khong tu focus
    # nut X luc enhance, chi tra focus khi dong.
    enhance = HELPER.split("function enhance")[1].split("function scan")[0]
    assert ".focus(" not in enhance


def test_all_auto_notification_groups_covered():
    # Toast/banner/pill dong.
    for marker in ("marubatsuToast",):
        assert marker in LAYOUT
    assert "MarubatsuNotify" in LAYOUT
    for marker in ("syncToast", "syncBanner", "syncBannerClose"):
        assert marker in SYNC, marker
    assert "offlineReadyPill" in SW and "MarubatsuNotify" in SW
    assert "kanjiCopyToast" in KANJI and "MarubatsuNotify" in KANJI
    assert "usernameSetupBanner" in AUTH
    # Copy/mini/inline trong trang.
    for marker in ('id="copyToast"', "data-notify-dismissible", "loadNotice",
                   "Không tải được dữ liệu học · kiểm tra mạng"):
        assert marker in STUDY, marker
    for marker in ('id="copyToast"', 'id="miniToast"',
                   "data-notify-dismissible"):
        assert marker in LOOKUP, marker
    for marker in ('id="savingWarning"', 'id="addStatus"'):
        assert marker in ADD, marker
    assert 'id="feedbackSuccess"' in FEEDBACK
    # Admin: trang thai/hoan tac/loi tu hien.
    for marker in ("vocabStatusBox", "promptStatus", "grammarUndoBox",
                   "foundationUndoBox", "ErrorBox"):
        assert marker in ADMIN, marker
    # Helper tu quet cac nhom inline/status con lai.
    for selector in (
        "#feedbackSuccess", "#savingWarning", "#addStatus",
        "#vocabStatusBox", "#promptStatus", "#grammarUndoBox",
        "#foundationUndoBox", "[id$=\"ErrorBox\"]", ".mgr-live",
        "#syncStatus", "#logoutStatus", "#requeueNote", "#writeStatus", "#loadNotice",
        ".mb-key-status",
    ):
        assert selector in HELPER, selector


def test_dismiss_does_not_cancel_work_or_lose_retry():
    # Banner X = De sau trong phien (ghi dismissed), viec cho con trong
    # profile; khong tu gop/xoa du lieu.
    assert "BANNER_DISMISSED_PREFIX" in SYNC
    assert "syncBannerClose" in SYNC
    # Loi dong bo giu Thu lai + alert ke ca khi co X.
    assert "syncToastRetry" in SYNC
    assert 'opts.error ? "alert" : "status"' in SYNC
    # Dong toast khong huy sync: khong co abort/cancel gan voi X.
    assert "notifyDismiss" not in SYNC or "abort" not in SYNC.split("notifyDismiss")[1][:400]


def test_long_notification_copy_shortened():
    # Cau dai rut gon vua du thong tin (bo sung 20:30).
    assert "Chưa chuẩn bị xong offline — giữ kết nối rồi mở lại trang" not in SW
    assert "Chưa sẵn sàng offline — mở lại trang khi có mạng" in SW
    assert "Đã có bản mới — sẽ tải lại sau khi đồng bộ xong" not in SW
    assert "Bản mới sẽ tải lại sau đồng bộ" in SW
    assert "Thoát hoặc tải lại trang không mất từ" not in ADD
