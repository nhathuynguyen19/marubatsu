"""UI Manager/Admin theo mock duoc duyet 12:59 15/12/2026.

Exact-sequence o QA Playwright; test nay khoa source + generated:
badge vai tro, 2FA step-up/may tin cay, tab Manager du 4 loai noi
dung + Ban nhap + Gop y, nhap toi da 50 muc, Admin duyet tung muc
(diff/duyet mot phan/xung dot khong duyet de), gop y tra loi truc
tiep khong email, cap/thu hoi Manager ly do bat buoc, Admin cu khong
bi khoa khi Backend chua co /admin/session.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
ADMIN = (ROOT / "frontend/src/content/admin/index.html").read_text(encoding="utf-8")
AUTH = (ROOT / "frontend/assets/auth.js").read_text(encoding="utf-8")
UI = (ROOT / "frontend/assets/manager-admin.js").read_text(encoding="utf-8")


def test_mount_and_gate_wiring():
    assert 'id="managerAdminRoot"' in ADMIN
    assert ADMIN.count('<script src="assets/manager-admin.js" defer></script>') == 1
    assert "MarubatsuManagerAdmin.gate(user)" in ADMIN
    assert "role !== 'admin' && role !== 'manager'" in ADMIN
    # Manager khong mo adminBox cu (Tai khoan/Prompt/Nhat ky/xoa han).
    assert "if (!allowed || role !== 'admin') return;" in ADMIN
    assert 'value="manager">Manager</option>' in ADMIN


def test_sidebar_and_avatar_entry_for_manager():
    assert "role === 'admin' || role === 'manager'" in AUTH
    assert "Quản lý nội dung" in AUTH
    assert "user.role === 'manager' || user.role === 'admin'" in AUTH


def test_step_up_trusted_device_and_sensitive_reauth():
    for needle in ("/admin/session", "/admin/step-up", "/admin/step-up/recovery",
                   "/admin/totp/enroll", "/admin/totp/confirm",
                   "/admin/trusted-devices", "remember_device",
                   "Nhớ máy này", "máy dùng chung", "ensureSensitive",
                   "Xác thực lại cho thao tác nhạy cảm"):
        assert needle in UI, needle
    # Hoc/dang nhap binh thuong khong hoi ma.
    assert "Học và đăng nhập bình thường không cần mã" in UI
    # Backend chua san sang: Admin giu luong cu, khong khoa.
    assert "err.status === 404" in UI
    assert "khu Admin hiện tại vẫn dùng như cũ" in UI
    assert "return state.role === 'admin'" in UI


def test_manager_tabs_draft_50_and_no_admin_areas():
    for label in ("Từ vựng", "Ngữ pháp", "Kiến thức nền", "Kanji",
                  "Bản nháp", "Góp ý", "Manager"):
        assert label in UI, label
    assert "var MAX_ITEMS = 50;" in UI
    assert "state.items.length >= MAX_ITEMS" in UI
    assert 'role="progressbar"' in UI and "aria-valuemax" in UI
    assert "/admin/drafts" in UI and "/submit" in UI and "/withdraw" in UI
    assert "Nháp của Manager khác: chỉ xem, không sửa được." in UI
    assert "Không xem tài khoản/email, không xóa hẳn." in UI
    # Manager khong co duong ghi thang/xoa han trong UI nay.
    for forbidden in ("hard-delete", "remove-origin", "convert-matching",
                      "/auth/admin/users' + btn", "chatbot-prompt"):
        assert forbidden not in UI, forbidden


def test_admin_review_queue_partial_and_conflict():
    for needle in ("/admin/review-queue", "Chờ duyệt", "Duyệt và xuất bản",
                   "Yêu cầu sửa lại", "Từ chối", "Đã xử lý ",
                   "Không duyệt đè", "Đang xuất bản", "Manager đề xuất",
                   "Ảnh hưởng quan hệ", "không duyệt tất cả"):
        assert needle in UI, needle
    assert "action !== 'approve' && !comment" in UI
    assert "conflict ? ' disabled" in UI


def test_feedback_direct_reply_masked_and_grant_revoke():
    assert "api('/feedback')" in UI
    assert "Trả lời trực tiếp (không qua email)" in UI
    assert "Người gửi ẩn danh" in UI
    assert "sender_name" in UI and "f.email" not in UI
    for needle in ("Cấp/thu hồi Manager", "Cấp Manager", "Thu hồi Manager",
                   "bắt buộc có lý do", "Không tự đổi vai trò của mình",
                   "Admin không hạ qua luồng Manager",
                   "/manager-role"):
        assert needle in UI, needle


def test_a11y_touch_and_no_lookbehind():
    assert 'role="tablist"' in UI and 'role="tabpanel"' in UI
    assert "aria-selected" in UI and "ArrowRight" in UI and "Home" in UI
    assert "min-height:44px" in UI
    assert "font-size:16px" in UI  # o nhap mobile/tablet chong iOS zoom
    assert "prefers-reduced-motion:reduce" in UI
    assert "body.study-minimal .mgr-scope-note" in UI
    assert "(?<=" not in UI and "(?<!" not in UI  # Safari iOS 15.8


def test_composer_lesson_id_vocab_grammar():
    # Backend #881: tao tu/ngu phap can lesson_id bai hoc that; composer
    # phai cho Manager chon khoa/bai tu catalog, khong tu bia/mac dinh.
    for needle in ("needsLesson: true", 'id="mgrCourse"', 'id="mgrLesson"',
                   "/catalog/courses", "/catalog/lessons?limit=1000",
                   "payload.lesson_id = lessonId",
                   "Chọn khóa và bài học cho mục này trước khi thêm vào nháp.",
                   "Giữ bài hiện tại"):
        assert needle in UI, needle
    # Chi create bat buoc; update de trong = giu bai cu, xoa mem/khoi
    # phuc khong gui lesson_id.
    assert "action === 'create' && !lessonId" in UI
    assert "action === 'create' || action === 'update'" in UI
    # Ngu phap gui truong Backend nhan (usage/meaning_vi), khong gui
    # 'meaning' la truong la bi clean_payload tu choi.
    assert "['usage', 'Cách dùng']" in UI
    assert "['meaning_vi', 'Nghĩa tiếng Việt']" in UI


def test_generated_admin_carries_ui():
    for path in ("frontend/src/content/admin/index.html", "frontend/content-only/admin.html"):
        gen = (ROOT / path).read_text(encoding="utf-8")
        assert "managerAdminRoot" in gen and "manager-admin" in gen, path
