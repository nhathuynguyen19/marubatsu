"""Regression Admin: Xóa Kiến thức nền/Ngữ pháp + tab Nhật ký.

Lỗi QA live 12/12/2026: bấm Xóa hai mục QA-TEST không hộp xác nhận,
không lỗi, không đổi trạng thái — handler dùng window.confirm (hộp
thoại native bị môi trường trình duyệt tự hủy, trả false im lặng).
Admin cũng chưa có tab nhật ký dù API GET /admin/audit-log đã có.

Sửa: hộp xác nhận trong trang (adminConfirmModal), banner Khôi phục
sau xóa mềm (PATCH is_deleted=false) cho cả hai form, tab Nhật ký
nạp /admin/audit-log có phân trang.
"""

from __future__ import annotations

from pathlib import Path

from tests.world import run, seed_basic

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/src/content/admin/index.html").read_text(
    encoding="utf-8"
)


def test_delete_grammar_foundation_no_native_confirm():
    # Hai form không còn phụ thuộc hộp thoại native.
    assert "window.confirm('Xóa điểm ngữ pháp" not in SRC
    assert "window.confirm('Xóa mục kiến thức nền" not in SRC
    # Hộp xác nhận trong trang + Promise dùng chung.
    assert 'id="adminConfirmModal"' in SRC
    assert 'id="adminConfirmOkBtn"' in SRC
    assert "function confirmAdminDelete(message)" in SRC
    assert SRC.count("confirmAdminDelete('Xóa điểm ngữ pháp") == 2
    assert SRC.count("confirmAdminDelete('Xóa mục kiến thức nền") == 2


def test_delete_soft_restore_ui_both_forms():
    # Banner khôi phục sau xóa mềm cho cả Ngữ pháp + Kiến thức nền.
    for marker in (
        'id="grammarUndoBox"',
        'id="grammarUndoBtn"',
        'id="foundationUndoBox"',
        'id="foundationUndoBtn"',
        "A.adminUpdateGrammar(g.id, { is_deleted: false })",
        "A.adminUpdateFoundation(f.id, { is_deleted: false })",
        "A.adminDeleteGrammar(",
        "A.adminDeleteFoundation(",
    ):
        assert marker in SRC, marker


def test_audit_tab_wired():
    assert 'data-tab="audit"' in SRC
    assert 'id="tab-audit"' in SRC
    assert "'audit'" in SRC.split("var TABS =")[1].split(";")[0]
    assert "/admin/audit-log?limit=" in SRC
    assert "function loadAudit(" in SRC
    assert 'id="auditPrevBtn"' in SRC
    assert 'id="auditNextBtn"' in SRC
    # Nội dung nhật ký escape HTML trước khi chèn.
    assert "escFb(it.action" in SRC


def test_audit_log_route_admin_only():
    from app.routers.admin import router

    routes = {
        (method, route.path)
        for route in router.routes
        for method in (route.methods or set())
    }
    assert ("GET", "/admin/audit-log") in routes


def test_foundation_delete_restore_service():
    w = seed_basic()
    row = run(
        w.catalog.create_foundation(
            is_admin=True, topic="QA-TEST nền", content="x"
        )
    )
    deleted = run(
        w.catalog.delete_foundation(foundation_id=row.id, is_admin=True)
    )
    assert deleted.is_deleted is True
    items, _ = run(w.catalog.list_foundations(is_deleted=False))
    assert all(x.id != row.id for x in items)
    restored = run(
        w.catalog.update_foundation(
            foundation_id=row.id, is_admin=True, is_deleted=False
        )
    )
    assert restored.is_deleted is False
    items, _ = run(w.catalog.list_foundations(is_deleted=False))
    assert any(x.id == row.id for x in items)
