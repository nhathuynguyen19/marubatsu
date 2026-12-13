"""Regression: Bang chu cai subtab Hoc, Chatbot tab chinh, mobile 4 tab.

Chu tich chot 16:48 13/12/2026: Bang chu cai thanh subtab trong Hoc,
Chatbot thanh tab chinh, mobile van 4 tab, bo nut noi chatbot che
content. Route/deep link cu /kana giu nguyen, active tab/subtab dung.
Bo sung 14/12/2026: an Chatbot khoi sidebar >=768px (da co bong bong
goc phai duoi), giu nguyen tab Chatbot o tabbar mobile <768px.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_bottomnav_four_tabs_chatbot_replaces_kana():
    html = read("frontend/src/partials/bottomnav.html")
    grid = html.split('grid grid-cols-4')[1].split("</div>")[0]
    tabs = re.findall(r'data-nav="([^"]+)"', grid)
    assert tabs == ["study-parent", "lookup", "add-words", "chatbot"]
    assert 'href="/chatbot" data-nav="chatbot"' in grid
    assert ">Chatbot</span>" in grid
    # Bang chu cai nam trong popup Hoc, khong con la tab chinh.
    submenu = html.split('id="studySubMenu"')[1]
    sub = re.findall(r'data-nav="([^"]+)"', submenu)
    assert sub == ["vocab", "grammar", "foundations", "kanji", "kana", "ranking"]
    assert 'href="/kana" data-nav="kana"' in submenu


def test_sidebar_kana_in_study_group_no_chatbot():
    html = read("frontend/src/partials/sidebar.html")
    order = re.findall(r'data-nav="([^"]+)"', html)
    assert order.index("kanji") < order.index("kana") < order.index("ranking")
    kana = [l for l in html.splitlines() if 'data-nav="kana"' in l][0]
    assert "lg:ml-4" in kana  # muc con nhom Hoc nhu anh em
    # Sidebar chi hien tu md (768px); Chatbot khong con muc o sidebar
    # vi >=768px da co bong bong, mobile dung tabbar rieng.
    assert 'id="sidebar" class="hidden md:flex' in html
    assert "chatbot" not in order
    assert 'href="/chatbot"' not in html
    assert ">Chatbot</span>" not in html
    # Tabbar mobile giu nguyen tab Chatbot.
    bottom = read("frontend/src/partials/bottomnav.html")
    assert 'class="md:hidden fixed bottom-0' in bottom
    assert 'href="/chatbot" data-nav="chatbot"' in bottom


def test_study_group_includes_kana_everywhere():
    assert "'kana'" in read("tools/build-pages.py").split("STUDY_GROUP")[1].split("\n")[0]
    shell = read("frontend/assets/tab-shell.js")
    assert "'kana', 'ranking']" in shell.split("STUDY_GROUP")[1].split("\n")[0]
    layout = read("frontend/assets/layout.js")
    assert layout.count('[data-nav="kana"]') >= 11  # cay menu + thu gon


def test_chatbot_page_route_and_shell_view():
    assert "'chatbot': ('chatbot.html', 'chatbot')" in read("tools/build-pages.py")
    assert "'chatbot'" in read("tools/build-pages.py").split("CONTENT_ONLY_SLUGS")[1].split(")")[0]
    assert '"/chatbot": "chatbot.html"' in read("app/frontend.py")
    assert '"/kana": "bang-chu-cai.html"' in read("app/frontend.py")  # route cu giu
    shell = read("frontend/assets/tab-shell.js")
    assert "'/chatbot'" in shell and "'/chatbot': 'chatbot'" in shell
    content = read("frontend/src/content/chatbot/index.html")
    assert 'id="mbChatMount"' in content
    gen_sw = read("tools/gen-sw.py")
    assert "'/chatbot'" in gen_sw and "content-only/chatbot.html" in gen_sw


def test_chatbot_mobile_tab_tablet_desktop_bubble():
    """Chu tich chot 16:53 13/12: mobile trong tab, >=768 bong bong noi."""
    js = read("frontend/assets/chatbot.js")
    assert "mbChatFab" not in js
    # Bong bong chi hien tu 768px, tron deu 56px goc phai duoi.
    assert "#mbChatBubble{display:none}" in js
    assert "@media(min-width:768px)" in js
    bubble = js.split("#mbChatBubble{position:fixed")[1].split("}")[0]
    assert "right:24px" in bubble and "bottom:24px" in bubble
    assert "width:56px" in bubble and "height:56px" in bubble
    assert "aspect-ratio:1" in bubble and "border-radius:999px" in bubble
    # Panel noi sat goc phai duoi (23:54), an mac dinh bang hidden.
    assert "#mbChatPanel.mb-chat-float{position:fixed" in js
    assert "#mbChatPanel[hidden]{display:none!important}" in js
    assert "aria-expanded" in js and "aria-controls', 'mbChatPanel'" in js
    # Mot panel duy nhat doi cho theo breakpoint, mobile inline trong tab.
    assert "matchMedia('(min-width: 768px)')" in js
    assert "getElementById('mbChatMount')" in js
    assert "mount.appendChild(els.panel)" in js
    assert "marubatsu:view-shown" in js
    # Mo/dong: bam bong bong mo khung + bong bong mat; nut X, bam
    # ngoai va Escape dong, bong bong hien lai, khong animation.
    assert "setFloatOpen(true, true)" in js
    assert "els.bubble.hidden = floating && floatOpen;" in js
    assert "bottom:24px;width:min(410px" in js
    assert "document.addEventListener('pointerdown'" in js
    assert "mb-chat-close" in js and "e.key === 'Escape'" in js
