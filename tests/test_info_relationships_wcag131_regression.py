"""Regression Info and Relationships WCAG 1.3.1 (ra 16/12/2026).

Ra DOM that 22 trang x 390/1440 (du lieu gia/stub, SW block) + quet source
Admin/Manager: landmark trung loai phai phan biet duoc, heading khong nhay
cap, bang du lieu co scope/nhan. Loi that:
- aside#sidebar la complementary khong nhan, trung loai voi aside phien/cai
  dat chatbot (da co nhan) -> danh sach landmark co muc vo danh.
- Tieu de opt-in chatbot la h3 trong khi h2 anh em (Phien/Cai dat) an,
  h1 an o mobile -> outline hien hinh nhay h1->h3 / chi co h3.
- 2 bang Admin (tu vung, tai khoan) th khong scope, bang khong nhan;
  bang markdown Kien thuc nen sinh th khong scope.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
FRONTEND = ROOT / "frontend"


def test_sidebar_aside_has_distinct_label():
    sidebar = (SRC / "partials/sidebar.html").read_text(encoding="utf-8")
    m = re.search(r'<aside id="sidebar"[^>]*>', sidebar)
    assert m, "khong thay aside#sidebar"
    assert 'aria-label="' in m.group(0), (
        f"aside#sidebar (complementary) thieu aria-label phan biet: {m.group(0)}")


def test_chatbot_optin_heading_is_h2():
    js = (FRONTEND / "assets/chatbot.js").read_text(encoding="utf-8")
    assert "el('h2', null, 'Bật Hỏi Marubatsu trên máy này?')" in js, (
        "tieu de opt-in chatbot phai la h2 (khong nhay cap tu h1)")
    assert ".mb-consent h2{" in js, "CSS .mb-consent phai theo h2 de giu thi giac"


def test_admin_tables_scope_and_label():
    admin = (SRC / "content/admin/index.html").read_text(encoding="utf-8")
    tables = re.findall(r"<table\b[^>]*>", admin)
    assert len(tables) == 2, f"Admin phai co 2 bang: {tables}"
    for tag in tables:
        assert 'aria-label="' in tag, f"bang Admin thieu nhan: {tag}"
    ths = re.findall(r"<th\b[^>]*>", admin)
    assert ths, "khong thay th o Admin"
    for tag in ths:
        assert 'scope="col"' in tag, f"th Admin thieu scope=col: {tag}"


def test_foundations_markdown_table_header_scope():
    page = (SRC / "content/foundations/index.html").read_text(encoding="utf-8")
    assert "'<th scope=\"col\">'" in page, (
        "bang markdown Kien thuc nen phai sinh th scope=col")


def test_generated_pages_carry_fixes():
    index = (FRONTEND / "index.html").read_text(encoding="utf-8")
    m = re.search(r'<aside id="sidebar"[^>]*>', index)
    assert m and 'aria-label="' in m.group(0), "generated thieu nhan sidebar"
    admin = (FRONTEND / "quan-tri.html").read_text(encoding="utf-8")
    assert admin.count('scope="col"') >= 10, "generated Admin thieu scope=col"
