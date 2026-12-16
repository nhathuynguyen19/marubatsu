"""Regression bypass blocks WCAG 2.4.1 (ra 16/12/2026).

Moi trang co sidebar/header lap lai truoc noi dung: nguoi dung ban phim
phai Tab qua toan bo dieu huong moi trang. Khoa: skip link la phan tu
tuong tac dau tien trong ca 3 layout, nhay toi main#mainContent
(tabindex=-1 de nhan focus), an ngoai man hinh khi chua focus va hien
ro >=44px khi focus; moi trang generated dung 1 main#mainContent;
nav sidebar/bottomnav co aria-label phan biet.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
FRONTEND = ROOT / "frontend"
LAYOUTS = ["layout.html", "layout-landing.html", "layout-standalone.html"]
SKIP = '<a class="mb-skip-link" href="#mainContent">Bỏ qua tới nội dung chính</a>'


def test_skip_link_first_in_all_layouts():
    for name in LAYOUTS:
        html = (SRC / name).read_text(encoding="utf-8")
        body = html.split("<body", 1)[1].split(">\n", 1)[1]
        assert SKIP in body, f"{name} thieu skip link"
        # skip link la phan tu dau tien sau the body (truoc sidebar/header)
        assert body.startswith(SKIP), f"{name} skip link khong dau body"


def test_skip_link_css_hidden_until_focus():
    for rel in ["tools/input.css", "frontend/assets/app.css"]:
        css = (ROOT / rel).read_text(encoding="utf-8")
        assert ".mb-skip-link {" in css, f"{rel} thieu CSS skip link"
        block = css.split(".mb-skip-link {", 1)[1].split("}", 1)[0]
        assert "position: fixed" in block
        assert "top: -100px" in block  # an ngoai man hinh khi chua focus
        assert "min-height: 44px" in block
        focus = css.split(".mb-skip-link:focus {", 1)[1].split("}", 1)[0]
        assert "top:" in focus and "-100px" not in focus


def test_every_generated_page_one_main_target():
    pages = [p for p in FRONTEND.glob("*.html")
             if not p.name.startswith("google")]
    assert len(pages) >= 21
    for p in pages:
        html = p.read_text(encoding="utf-8")
        mains = re.findall(r"<main\b[^>]*>", html)
        assert len(mains) == 1, f"{p.name}: {len(mains)} main"
        assert 'id="mainContent"' in mains[0], f"{p.name} main thieu id"
        assert 'tabindex="-1"' in mains[0], f"{p.name} main thieu tabindex"
        assert SKIP in html, f"{p.name} thieu skip link"


def test_nav_landmarks_labelled():
    sidebar = (SRC / "partials" / "sidebar.html").read_text(encoding="utf-8")
    bottom = (SRC / "partials" / "bottomnav.html").read_text(encoding="utf-8")
    assert '<nav aria-label="Điều hướng chính"' in sidebar
    assert 'aria-label="Điều hướng chính trên điện thoại"' in bottom
