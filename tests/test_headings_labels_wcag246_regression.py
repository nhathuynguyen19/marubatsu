"""WCAG 2.4.6 Headings and Labels.

Nut hanh dong lap tren tung hang Admin/Manager/chuong phai co ten truy
cap kem doi tuong (bat dau dung chu nhin thay, giu Label in Name 2.5.3),
de nguoi khiem thi duyet danh sach nut phan biet duoc nut thuoc muc nao,
tranh bam nham Xoa/Khoa/Duyet.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADMIN = (ROOT / "frontend/src/content/admin/index.html").read_text(encoding="utf-8")
ANN = (ROOT / "frontend/assets/announcements-admin.js").read_text(encoding="utf-8")
MGR = (ROOT / "frontend/assets/manager-admin.js").read_text(encoding="utf-8")


def test_admin_vocab_row_buttons_name_the_word():
    assert "aria-label=\"Sửa: từ ' + esc(w.written_form" in ADMIN
    assert "aria-label=\"Khôi phục: từ ' + esc(w.written_form" in ADMIN
    assert "aria-label=\"Xóa: từ ' + esc(w.written_form" in ADMIN


def test_admin_user_row_buttons_name_the_account():
    assert "'Đang mở — Khóa tài khoản '" in ADMIN
    assert "'Đã khóa — Mở lại tài khoản '" in ADMIN
    assert "esc(u.name || u.email || u.id) + '\"');" in ADMIN
    assert "aria-label=\"Xóa: tài khoản ' + esc(u.name || u.email" in ADMIN


def test_admin_grammar_foundation_row_buttons_name_the_item():
    assert "aria-label=\"Sửa: điểm ngữ pháp ' + esc(g.title || g.pattern" in ADMIN
    assert "aria-label=\"Xóa: điểm ngữ pháp ' + esc(g.title || g.pattern" in ADMIN
    assert "aria-label=\"Sửa: mục kiến thức nền ' + esc(f.topic" in ADMIN
    assert "aria-label=\"Xóa: mục kiến thức nền ' + esc(f.topic" in ADMIN


def test_announcement_row_buttons_name_the_announcement():
    for verb in ("Sửa", "Xem trước", "Duyệt đăng", "Bỏ nháp", "Ẩn", "Khôi phục"):
        assert "aria-label=\"" + verb + ": thông báo ' + esc(it.title" in ANN, verb


def test_manager_review_buttons_name_the_item():
    assert "aria-label=\"Duyệt và xuất bản: mục ' + esc(typeLabel(item.content_type))" in MGR
    assert "aria-label=\"Yêu cầu sửa lại: mục ' + esc(typeLabel(item.content_type))" in MGR
    assert "aria-label=\"Từ chối: mục ' + esc(typeLabel(item.content_type))" in MGR
    assert "aria-label=\"Rút nháp #' + esc(draft.id)" in MGR
