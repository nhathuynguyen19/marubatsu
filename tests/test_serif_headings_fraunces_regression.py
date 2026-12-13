"""Regression: serif tieu de/logo/hero = Fraunces (font /gioi-thieu),
noi dung sans Be Vietnam Pro, tieng Nhat giu Shippori Mincho/Noto Sans JP.
Chu tich chot 12/12/2026: dung font serif trong anh "Tieng Nhat kho, co
Marubatsu" cho tieu de/logo/hero, khong doi font tieng Nhat.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"


def read(p):
    return (ROOT / p).read_text(encoding="utf-8")


def test_page_title_partials_fraunces():
    for name in ("page-header.html", "page-header-card.html", "page-title.html"):
        t = read(f"frontend/src/partials/{name}")
        assert 'class="font-fraunces' in t and "@@PAGE_TITLE@@" in t, name


def test_logo_and_hero_fraunces_jp_unchanged():
    sidebar = read("frontend/src/partials/sidebar.html")
    assert "font-fraunces" in sidebar and "Marubatsu" in sidebar
    assert "font-mincho" in sidebar and "まるばつ" in sidebar  # JP giu mincho
    footer = read("frontend/src/partials/footer.html")
    assert "font-fraunces" in footer
    home = read("frontend/src/content/home/index.html")
    # Home #378 (phong cach /gioi-thieu): Fraunces qua CSS .hm, khong class
    assert ".hm h1{font-family:'Fraunces',serif" in home
    assert ".hm .block-head h2{font-family:'Fraunces',serif" in home
    assert ".hm .account h2{font-family:'Fraunces',serif" in home
    assert "Shippori Mincho B1" in home  # watermark まる khong doi font JP
    gt = read("frontend/src/content/gioi-thieu/index.html")
    assert ".hero h1{font-family:'Fraunces',serif" in gt
    assert "Tiếng Nhật khó" in gt


def test_admin_headings_fraunces_body_sans():
    admin = read("frontend/src/content/admin/index.html")
    h2 = re.findall(r"<h2 class=\"([^\"]*)\"", admin)
    assert h2 and all("font-fraunces" in c for c in h2), h2
    # tieu de trang Admin qua partial page-header (da Fraunces o test tren)
    assert "partials/page-header.html" in admin and "Quản trị" in admin


def test_study_title_fraunces():
    study = read("frontend/src/content/study/index.html")
    assert "#studyPageTitle { font-family: 'Fraunces', serif;" in study


def test_font_loading_self_hosted_vietnamese_subset():
    fonts = read("frontend/assets/fonts.css")
    # Fraunces subset vietnamese: dau tieng Viet day du (U+1EA0-1EF9, Đ, ơ, ư...)
    assert "font-family: 'Fraunces'" in fonts
    assert "U+1EA0-1EF9" in fonts and "U+0110-0111" in fonts
    assert "font-display: swap" in fonts
    layout = read("frontend/src/layout.html")
    assert "assets/fonts.css" in layout
    assert "fonts.googleapis" not in layout  # tu host, cache hash/SW
    # body sans + JP khong doi
    cfg = read("tools/tailwind.config.js")
    assert "Be Vietnam Pro" in cfg and "Noto Sans JP" in cfg
    assert "fraunces: ['Fraunces', 'serif']" in cfg
    assert "Shippori Mincho B1" in cfg
