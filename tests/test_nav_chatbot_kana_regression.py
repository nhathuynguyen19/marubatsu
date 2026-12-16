"""Regression: Bảng chữ cái subtab Học, Xếp hạng tab chính, chatbot bong bóng.

Đặc tả hiện hành 15/12/2026: tabbar mobile Học · Tra cứu · Ghi chép ·
Xếp hạng; Bảng chữ cái nằm trong nhóm Học; Xếp hạng là mục cấp chính
ngoài nhóm Học ở sidebar tablet/desktop; chatbot mở bằng bong bóng
GIF ở mọi cỡ (mobile bottom sheet, tablet/desktop panel gọn), không
còn tab/mục Chatbot trong tabbar/sidebar. Route/deep link /kana và
/chatbot vẫn giữ.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_bottomnav_four_tabs_ranking_replaces_chatbot():
    html = read("frontend/src/partials/bottomnav.html")
    grid = html.split('grid grid-cols-4')[1].split("</div>")[0]
    tabs = re.findall(r'data-nav="([^"]+)"', grid)
    assert tabs == ["study-parent", "lookup", "add-words", "ranking"]
    assert re.search(r'href="/ranking"[^>]*data-nav="ranking"', grid)
    assert ">Xếp hạng</span>" in grid
    assert 'data-nav="chatbot"' not in html
    # Bảng chữ cái nằm trong popup Học; Xếp hạng không còn là mục con.
    submenu = html.split('id="studySubMenu"')[1]
    sub = re.findall(r'data-nav="([^"]+)"', submenu)
    assert sub == ["vocab", "grammar", "foundations", "kanji", "kana"]
    assert re.search(r'href="/kana"[^>]*data-nav="kana"', submenu)


def test_sidebar_kana_in_study_group_no_chatbot():
    html = read("frontend/src/partials/sidebar.html")
    order = re.findall(r'data-nav="([^"]+)"', html)
    assert order.index("kanji") < order.index("kana") < order.index("ranking")
    kana = [l for l in html.splitlines() if 'data-nav="kana"' in l][0]
    assert "lg:ml-4" in kana  # mục con nhóm Học như anh em
    ranking = [l for l in html.splitlines() if 'data-nav="ranking"' in l][0]
    assert "lg:ml-4" not in ranking  # Xếp hạng cấp chính ngoài nhóm Học
    assert 'title="Xếp hạng" aria-label="Xếp hạng"' in ranking
    # Sidebar chỉ hiện từ md (768px); Chatbot không có mục ở sidebar
    # hay tabbar vì mọi cỡ đều dùng bong bóng GIF.
    assert 'id="sidebar" aria-label="Thanh bên điều hướng" class="hidden md:flex' in html
    assert "chatbot" not in order
    assert 'href="/chatbot"' not in html
    assert ">Chatbot</span>" not in html
    bottom = read("frontend/src/partials/bottomnav.html")
    assert 'class="md:hidden fixed bottom-0' in bottom
    assert re.search(r'href="/ranking"[^>]*data-nav="ranking"', bottom)
    assert 'data-nav="chatbot"' not in bottom


def test_study_group_includes_kana_not_ranking_everywhere():
    build_group = read("tools/build-pages.py").split("STUDY_GROUP")[1].split("\n")[0]
    assert "'kana'" in build_group and "'ranking'" not in build_group
    shell = read("frontend/assets/tab-shell.js")
    shell_group = shell.split("STUDY_GROUP")[1].split("\n")[0]
    assert shell_group.strip() == "= ['vocab', 'grammar', 'foundations', 'kanji', 'kana'];"
    layout = read("frontend/assets/layout.js")
    assert layout.count('[data-nav="kana"]') >= 11  # cây menu + thu gọn


def test_chatbot_page_route_and_shell_view():
    assert "'chatbot': ('chatbot.html', 'chatbot')" in read("tools/build-pages.py")
    assert "'chatbot'" in read("tools/build-pages.py").split("CONTENT_ONLY_SLUGS")[1].split(")")[0]
    assert '"/chatbot": "chatbot.html"' in read("app/frontend.py")
    assert '"/kana": "bang-chu-cai.html"' in read("app/frontend.py")  # route cũ giữ
    shell = read("frontend/assets/tab-shell.js")
    assert "'/chatbot'" in shell and "'/chatbot': 'chatbot'" in shell
    content = read("frontend/src/content/chatbot/index.html")
    assert 'id="mbChatMount"' in content
    gen_sw = read("tools/gen-sw.py")
    assert "'/chatbot'" in gen_sw and "content-only/chatbot.html" in gen_sw


def test_chatbot_bubble_all_sizes_mobile_sheet_tablet_panel():
    """Bong bóng mọi cỡ: mobile bottom sheet, >=768 panel gọn 400x600."""
    js = read("frontend/assets/chatbot.js")
    assert "mbChatFab" not in js
    # Mobile: bong bóng tròn 54px trên tabbar, tabbar ẩn thì hạ xuống.
    bubble = js.split("#mbChatBubble{position:fixed")[1].split("}")[0]
    assert "right:16px" in bubble
    assert "bottom:calc(76px + env(safe-area-inset-bottom,0px))" in bubble
    assert "width:54px" in bubble and "height:54px" in bubble
    assert "aspect-ratio:1" in bubble and "border-radius:999px" in bubble
    assert "body.mb-tabbar-hidden #mbChatBubble{bottom:calc(14px" in js
    # Tablet/desktop: bong bóng 48px góc phải dưới, panel tối đa 400x600.
    assert "@media(min-width:768px)" in js
    assert "#mbChatBubble{right:24px;bottom:24px;width:48px;height:48px;z-index:80}" in js
    assert (
        "#mbChatPanel.mb-chat-float{position:fixed;left:auto;top:auto;"
        "right:16px;bottom:16px;transform:none;"
        "width:clamp(360px,calc(100vw - 32px),400px);"
        "height:min(600px,calc(100dvh - 32px))"
    ) in js
    # Mobile: bottom sheet 84dvh bo hai góc trên, có tay nắm kéo đóng.
    assert "@media(max-width:767px)" in js
    assert "#mbChatPanel.mb-chat-mobile-sheet{position:fixed;left:0;right:0;" in js
    assert "height:84dvh;max-height:84dvh" in js
    assert "border-radius:24px 24px 0 0" in js
    assert ".mb-sheet-handle{display:flex" in js
    # Ẩn mặc định bằng hidden; aria đồng bộ trạng thái mở/đóng.
    assert "#mbChatPanel[hidden],#mbChatBubble[hidden],#mbChatModalScrim[hidden]{display:none!important}" in js
    assert "aria-expanded" in js and "aria-controls', 'mbChatPanel'" in js
    assert "aria-haspopup', 'dialog'" in js
    # Một panel duy nhất gắn vào body; mount /chatbot chỉ là dấu deep link.
    assert "matchMedia('(min-width: 768px)')" in js
    assert "getElementById('mbChatMount')" in js
    assert "document.body.appendChild(els.panel)" in js
    assert "marubatsu:view-shown" in js
    # Mở/đóng: bấm bong bóng mở + bong bóng ẩn; X/Escape/backdrop/kéo
    # xuống đóng và trả focus về bong bóng.
    assert "setFloatOpen(true, true)" in js
    assert "els.bubble.hidden = floatOpen;" in js
    assert "els.modalScrim.hidden = !floatOpen;" in js
    assert "mb-chat-close" in js and "e.key !== 'Escape'" in js
    assert "requestCloseChat" in js
    assert "els.bubble.focus()" in js
