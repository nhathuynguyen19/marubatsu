"""Multiple Ways WCAG 2.4.5 toan frontend.

Moi trang phai toi duoc bang it nhat hai duong (dieu huong chinh,
footer, link lien quan, sitemap), tru trang la buoc/ket qua cua mot
quy trinh (quen/dat lai mat khau, xac minh email).

Ra 16/12/2026: trang hoc chinh co sidebar + tabbar mobile + link
lien quan; trang cong khai co them sitemap.xml; Gioi thieu/Chinh
sach/Dieu khoan co footer + sitemap/link form; Dang nhap/Dang ky co
header + link cheo; Quan tri co sidebar + dropdown ho so. Bug that:
trang /chatbot khong co link dieu huong nao (chi bong bong mo panel,
trang day du chi toi bang go URL/fallback loi tai), /profile chi co
dropdown ho so (banner username chi cho tai khoan cu). Sua: footer
dung chung them link Chatbot + Ho so 44px tren moi trang.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGES = sorted(
    p for p in (ROOT / "frontend").glob("*.html")
    if not p.name.startswith("google")
)


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")


def _footer_hrefs(html):
    m = re.search(r"<footer.*?</footer>", html, re.S)
    assert m, "thieu footer"
    return re.findall(r'href="([^"]+)"', m.group(0))


def test_chatbot_and_profile_reachable_from_footer_every_page():
    for page in PAGES:
        hrefs = _footer_hrefs(page.read_text(encoding="utf-8"))
        assert "/chatbot" in hrefs, page.name
        assert "/profile" in hrefs, page.name


def test_footer_chatbot_profile_links_are_44px_and_labelled():
    footer = _read("frontend/src/partials/footer.html")
    for href, label in (("/chatbot", "Chatbot"), ("/profile", "Hồ sơ")):
        m = re.search(r'<a href="' + href + r'"[^>]*style="min-height:44px"'
                      r"[^>]*>" + label + r"</a>", footer)
        assert m, href


def test_main_sections_have_nav_and_related_links():
    sidebar = _read("frontend/src/partials/sidebar.html")
    bottomnav = _read("frontend/src/partials/bottomnav.html")
    for route in ("/study", "/grammar", "/foundations", "/kanji",
                  "/kana", "/ranking", "/lookup", "/add-words"):
        assert f'href="{route}"' in sidebar, route
        assert f'href="{route}"' in bottomnav, route


def test_public_pages_also_in_sitemap():
    seo = _read("app/seo.py")
    for route in ("/", "/study", "/grammar", "/foundations", "/lookup",
                  "/kana", "/kanji", "/ranking", "/gioi-thieu",
                  "/privacy-policy", "/terms-of-use"):
        assert f'"{route}":' in seo, route
    assert '"/sitemap.xml"' in seo


def test_auth_and_admin_have_second_way():
    header = _read("frontend/src/partials/header.html")
    assert 'href="/login"' in header
    login = _read("frontend/src/content/login/index.html")
    register = _read("frontend/src/content/register/index.html")
    assert 'href="/register"' in login
    assert 'href="/login"' in register
    # Quan tri: sidebar + dropdown ho so (auth.js)
    assert 'href="/admin"' in _read("frontend/src/partials/sidebar.html")
    assert 'href="/admin"' in _read("frontend/assets/auth.js")
    # Ho so: dropdown (auth.js) + footer (duong thu hai)
    assert 'href="/profile"' in _read("frontend/assets/auth.js")
    assert 'href="/profile"' in _read("frontend/src/partials/footer.html")
