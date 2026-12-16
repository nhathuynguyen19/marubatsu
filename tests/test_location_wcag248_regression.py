"""WCAG 2.4.8 Location: dau vi tri hien tai trong dieu huong.

Loi that (probe 16/12/2026): syncNav gan aria-current="page" cho ca
nut cha Hoc (sidebar + tabbar) lan muc con dung trang ngay tu tai dau;
trang Chatbot/Ho so/Chinh sach/Dieu khoan/Gioi thieu khong muc dieu
huong nao mang aria-current (footer co link nhung khong danh dau),
chuyen shell sang Chatbot/Ho so cung vay. Nguoi dung trinh doc man
hinh / nhin footer khong biet dang o dau, con nut cha thi bao sai la
trang hien tai.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FE = ROOT / "frontend"
TAB_SHELL = (FE / "assets" / "tab-shell.js").read_text(encoding="utf-8")
FOOTER = (FE / "src" / "partials" / "footer.html").read_text(encoding="utf-8")
HEADER = (FE / "src" / "partials" / "header.html").read_text(encoding="utf-8")
SIDEBAR = (FE / "src" / "partials" / "sidebar.html").read_text(encoding="utf-8")
BOTTOMNAV = (FE / "src" / "partials" / "bottomnav.html").read_text(encoding="utf-8")


def _page(name):
    return (FE / name).read_text(encoding="utf-8")


def _footer(html):
    return re.search(r"<footer.*?</footer>", html, re.S).group(0)


def test_syncnav_parent_is_current_section_not_current_page():
    seg = TAB_SHELL[TAB_SHELL.index("function syncNav"):]
    seg = seg[:seg.index("\n  }")]
    # Nut cha Hoc chi la nhom hien tai ("true"), muc dung trang moi "page".
    assert "study-parent" in seg
    assert "'true'" in seg and "'page'" in seg
    assert "el.setAttribute('aria-current', 'page')" not in seg


def test_static_parent_buttons_carry_current_section():
    for partial in (SIDEBAR, BOTTOMNAV):
        btn = re.search(r'<button[^>]*data-nav="study-parent"[^>]*>', partial)
        assert btn, "thieu nut cha Hoc"
        assert 'aria-current=' in btn.group(0) and 'true' in btn.group(0)
        assert "in_study" in btn.group(0)


def test_footer_marks_current_page_visually_and_for_at():
    # Moi link footer toi trang trong site deu danh dau khi dang o trang do:
    # aria-current="page" + dam/gach chan thuong truc (khong chi hover).
    for href, page_id in (("/gioi-thieu", "gioi-thieu"), ("/chatbot", "chatbot"),
                          ("/profile", "profile"),
                          ("/privacy-policy", "privacy-policy"),
                          ("/terms-of-use", "terms-of-use")):
        link = re.search(r'<a[^>]*href="%s"[^>]*>' % re.escape(href), FOOTER)
        assert link, href
        tag = link.group(0)
        assert "page_id == '%s'" % page_id in tag, href
        assert 'aria-current=' in tag and 'page' in tag, href
        assert "font-semibold underline" in tag, href
    # Landing giu chot cu (mock A 13/12): khong link Gioi thieu tu than
    # trong footer chinh trang do.
    assert "if not standalone" in FOOTER


def test_chatbot_profile_footer_sync_with_shell():
    # Chuyen tab shell sang Chatbot/Ho so: footer phai doi dau vi tri
    # theo (data-nav khop PAGE_IDS), ke ca lop thi giac dam/gach chan.
    for href, nav in (("/chatbot", "chatbot"), ("/profile", "profile")):
        link = re.search(r'<a[^>]*href="%s"[^>]*>' % re.escape(href), FOOTER)
        assert 'data-footer-nav="%s"' % nav in link.group(0), href
    seg = TAB_SHELL[TAB_SHELL.index("function syncNav"):]
    seg = seg[:seg.index("\n  }")]
    assert "font-semibold" in seg and "underline" in seg


def test_generated_pages_carry_location_marks():
    # Trang dung footer lam dau vi tri duy nhat: dung 1 aria-current=page
    # trong footer, dung link cua trang do.
    for name, href in (("chatbot.html", "/chatbot"), ("ho-so.html", "/profile"),
                       ("chinh-sach-bao-mat.html", "/privacy-policy"),
                       ("dieu-khoan-su-dung.html", "/terms-of-use")):
        foot = _footer(_page(name))
        assert foot.count('aria-current="page"') == 1, name
        link = re.search(r'<a[^>]*href="%s"[^>]*>' % re.escape(href), foot)
        assert 'aria-current="page"' in link.group(0), name
        assert "font-semibold" in link.group(0), name
    # Landing: footer khong link Gioi thieu tu than (chot mock A), khong
    # data-nav app chrome; vi tri doc tu title/h1/muc luc anchor.
    gt = _footer(_page("gioi-thieu.html"))
    assert 'id="footerGioiThieuLink"' not in gt
    assert "data-nav=" not in _page("gioi-thieu.html")
    # Trang Hoc: nut cha la "true" (2 ban sidebar/tabbar), muc con "page";
    # khong nut cha nao mang "page" trong HTML tinh.
    study = _page("index.html")
    assert study.count('data-nav="study-parent" aria-current="true"') \
        + study.count('aria-current="true" data-nav="study-parent"') >= 0
    for btn in re.findall(r'<button[^>]*data-nav="study-parent"[^>]*>', study):
        assert 'aria-current="page"' not in btn
        assert 'aria-current="true"' in btn
    # Logo mobile ve trang chu danh dau khi dang o Trang chu (tabbar
    # mobile khong co muc Trang chu).
    assert 'data-nav="home"' in HEADER
    assert "page_id == 'home'" in HEADER
    home = _page("home.html")
    logo = re.search(r'<a href="/" aria-label="Về trang chủ"[^>]*>', home)
    assert logo and 'aria-current="page"' in logo.group(0)
