"""WCAG 3.2.3 Consistent Navigation + 3.2.6 Consistent Help.

Dieu huong lap lai (sidebar, tabbar mobile, footer) phai giu cung thu
tu tuong doi tren moi trang; co che tro giup Gop y/Bao loi phai nam
cung vi tri tuong doi trong footer moi trang. Landing /gioi-thieu
khong sidebar/tabbar (chot rieng) nhung footer giu thu tu con.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = sorted(
    p for p in (ROOT / "frontend").glob("*.html")
    if not p.name.startswith("google")
)

SIDEBAR = ["/", "/", "/study", "/grammar", "/foundations", "/kanji",
           "/kana", "/ranking", "/lookup", "/add-words", "/admin"]
BOTTOMNAV = ["/lookup", "/add-words", "/ranking", "/study", "/grammar",
             "/foundations", "/kanji", "/kana"]
FOOTER = ["/gioi-thieu", "/chatbot", "/profile",
          "/privacy-policy", "/terms-of-use",
          "https://kanjivg.tagaini.net/",
          "https://creativecommons.org/licenses/by-sa/3.0/"]


def _seq(html, pattern):
    m = re.search(pattern, html, re.S)
    if not m:
        return None
    return re.findall(r'href="([^"]+)"', m.group(0))


def _html(page):
    return page.read_text(encoding="utf-8")


def test_sidebar_and_bottomnav_order_identical_every_app_page():
    for page in PAGES:
        html = _html(page)
        if page.name == "gioi-thieu.html":
            assert _seq(html, r'<aside[^>]*id="sidebar".*?</aside>') is None
            assert _seq(html, r'<nav id="bottomNav".*?</nav>') is None
            continue
        assert _seq(html, r'<aside[^>]*id="sidebar".*?</aside>') == SIDEBAR, page.name
        assert _seq(html, r'<nav id="bottomNav".*?</nav>') == BOTTOMNAV, page.name


def test_footer_order_identical_and_landing_keeps_subsequence():
    for page in PAGES:
        foot = _seq(_html(page), r"<footer.*?</footer>")
        if page.name == "gioi-thieu.html":
            assert foot == [h for h in FOOTER if h != "/gioi-thieu"]
        else:
            assert foot == FOOTER, page.name


def test_help_mechanism_same_relative_position_every_page():
    for page in PAGES:
        html = _html(page)
        footer = re.search(r"<footer.*?</footer>", html, re.S).group(0)
        assert footer.count('id="feedbackFooterBtn"') == 1, page.name
        assert 'aria-label="Góp ý / Báo lỗi"' in footer, page.name
        # Cung vi tri tuong doi: sau Dieu khoan, truoc Tai lai trang.
        assert (footer.index("/terms-of-use")
                < footer.index('id="feedbackFooterBtn"')
                < footer.index('id="footerReloadBtn"')), page.name


def test_nav_and_footer_come_from_single_shared_partials():
    layout = (ROOT / "frontend/src/layout.html").read_text(encoding="utf-8")
    landing = (ROOT / "frontend/src/layout-landing.html").read_text(encoding="utf-8")
    for inc in ("partials/sidebar.html", "partials/bottomnav.html",
                "partials/footer.html"):
        assert inc in layout, inc
    assert "partials/footer.html" in landing
