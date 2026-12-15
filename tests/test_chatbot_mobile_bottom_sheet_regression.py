"""Exact-sequence regression: chatbot mobile bottom sheet (15/12/2026).

Chu tich chon bottom sheet thay modal mobile: bong bong GIF goc duoi
dong bo tabbar an/hien, tabbar doi Chatbot -> Xep hang, Xep hang cap
chinh sidebar tablet/desktop ngoai Hoc, keo handle/canh tren dong,
backdrop/Escape/X/Back, sessions/settings gon mobile + day du
tablet/desktop, panel tablet/desktop gon 360-400 x <=600.
"""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")
LAYOUT = (ROOT / "frontend/assets/layout.js").read_text(encoding="utf-8")
SHELL = (ROOT / "frontend/assets/tab-shell.js").read_text(encoding="utf-8")
BUILD = (ROOT / "tools/build-pages.py").read_text(encoding="utf-8")
BOTTOM = (ROOT / "frontend/src/partials/bottomnav.html").read_text(encoding="utf-8")
SIDEBAR = (ROOT / "frontend/src/partials/sidebar.html").read_text(encoding="utf-8")
HEADER = (ROOT / "frontend/src/partials/header.html").read_text(encoding="utf-8")


def test_tabbar_ranking_and_sidebar_ranking_top_level():
    tabs = re.findall(r'data-nav="([^"]+)"', BOTTOM.split('id="studySubMenu"')[0])
    assert tabs == ["study-parent", "lookup", "add-words", "ranking"]
    assert 'data-nav="chatbot"' not in BOTTOM
    submenu = BOTTOM.split('id="studySubMenu"', 1)[1]
    assert 'data-nav="ranking"' not in submenu
    assert submenu.count('class="study-sub-item ') == 5
    study_sub = SIDEBAR.split('id="studyNavSub"', 1)[1].split("</div>", 1)[0]
    assert 'data-nav="ranking"' not in study_sub
    assert SIDEBAR.index('data-nav="ranking"') > SIDEBAR.index('id="studyNavGroup"')
    assert SIDEBAR.index('data-nav="ranking"') < SIDEBAR.index('data-nav="lookup"')
    assert "lg:ml-4" not in re.search(
        r'<a href="/ranking"[^>]*>', SIDEBAR).group(0)
    assert "ranking" not in re.search(
        r"STUDY_GROUP = \[(.*?)\]", SHELL).group(1)
    assert "ranking" not in re.search(
        r"STUDY_GROUP = \{(.*?)\}", BUILD).group(1)
    assert "path === '/ranking'" not in LAYOUT.split("onStudyPage", 1)[1].split(";", 1)[0]


def test_mobile_bubble_syncs_tabbar_chrome():
    assert 'id="appHeader"' in HEADER
    assert "mb-chrome-hidden" in LAYOUT
    assert "mb-tabbar-hidden" in LAYOUT
    assert "#mbChatBubble{position:fixed;right:16px;bottom:calc(76px + env(safe-area-inset-bottom,0px));width:54px;height:54px" in JS
    assert "body.mb-tabbar-hidden #mbChatBubble{bottom:calc(14px + env(safe-area-inset-bottom,0px))" in JS
    assert "opacity:1;pointer-events:auto" in JS
    assert "mb-bubble-new-badge" in JS
    assert "tab.querySelector('.mb-tab-new-badge')" not in JS


def test_bottom_sheet_geometry_drag_and_close_paths():
    for needle in [
        "mb-chat-mobile-sheet",
        "height:84dvh",
        "border-radius:24px 24px 0 0",
        "z-index:90",
        "mb-sheet-handle",
        "sheetHandle.setAttribute('aria-label', 'Kéo xuống để đóng Hỏi Marubatsu')",
        "function wireSheetDrag()",
        "pointerdown",
        "pointermove",
        "pointerup",
        "dy > 110",
        "dy > 24 && velocity > 0.55",
        "mb-sheet-dragging",
        "mb-sheet-closing",
        "modalScrim.addEventListener('click', requestCloseChat)",
        "closeBtn.addEventListener('click', requestCloseChat)",
        "history.pushState({ mbChatModal: true }",
        "window.history.back()",
    ]:
        assert needle in JS, needle
    assert "bottom:66px" not in JS


def test_sheet_focus_scroll_keyboard_a11y():
    for needle in [
        "modalReturn = { title: document.title, scrollY: window.scrollY || 0, chromeHidden:",
        "restoreMobileChrome(ret.chromeHidden, ret.headerHidden)",
        "trapChatFocus(e)",
        "els.bubble.focus()",
        "aria-modal",
        "syncMobileKeyboardViewport",
        "window.visualViewport",
        "font-size:16px",
        "env(safe-area-inset-bottom,0px)",
        "prefers-reduced-motion:reduce",
    ]:
        assert needle in JS, needle
    assert "user-scalable=no" not in JS
    assert "(?<=" not in JS and "(?<!" not in JS


def test_compact_tablet_desktop_panel_sessions_settings():
    assert "width:clamp(360px,calc(100vw - 32px),400px)" in JS
    assert "height:min(600px,calc(100dvh - 32px))" in JS
    assert "right:16px;bottom:16px" in JS
    assert "width:min(1180px" not in JS
    assert "height:min(860px" not in JS
    # Sessions/settings overlay trong panel gon, khong ep main con ~100px.
    assert ".mb-sessions{position:absolute;top:0;left:0;bottom:0;width:min(340px,86%)" in JS
    assert ".mb-settings{position:absolute;top:0;right:0;bottom:0;width:min(400px,100%)" in JS
    assert "els.sessionsOutside.classList.toggle('on', open && w >= 768)" in JS
    assert "toggleSettings(false, true)" in JS
    assert "setSidebarOpen(false)" in JS


def test_mobile_sessions_settings_are_bottom_sheets():
    assert ".mb-sessions{position:absolute;left:0;right:0;bottom:0;top:auto;width:100%;height:min(72dvh,640px)" in JS
    assert ".mb-settings{position:absolute;left:0;right:0;bottom:0;top:auto;width:100%;height:min(82dvh,720px)" in JS
    assert "border-radius:24px 24px 0 0" in JS


def test_chat_scroll_never_scrolls_horizontally():
    # Chu tich 03:10 15/12: vuot cheo/ngang trong bottom sheet lam noi
    # dung lech trai. Lop cuon tin chi cuon doc; bang cuon ngang trong
    # khoi rieng; chuoi dai model/key/code/thinking phai wrap.
    for needle in [
        ".mb-chat-scroll{flex:1;min-height:0;min-width:0;max-width:100%;overflow-x:hidden;overflow-y:auto;overscroll-behavior:contain;touch-action:pan-y}",
        ".mb-chat-inner{max-width:780px;margin:0 auto;padding:20px 16px 12px;display:flex;flex-direction:column;gap:20px;min-width:0;box-sizing:border-box}",
        ".mb-msg{display:flex;flex-direction:column;gap:8px;min-width:0;max-width:100%}",
        ".mb-a-body{width:100%;max-width:680px;display:flex;flex-direction:column;gap:8px;min-width:0;box-sizing:border-box}",
        ".mb-answer{font-size:14.5px;white-space:pre-wrap;word-break:break-word;overflow-wrap:anywhere;min-width:0;max-width:100%}",
        ".mb-bubble-user{background:var(--mb-bubble);color:#fff;border:1px solid var(--mb-bubble);border-radius:18px 18px 4px 18px;padding:11px 15px;max-width:min(85%,560px);font-size:14.5px;white-space:pre-wrap;word-break:break-word;overflow-wrap:anywhere;min-width:0;box-sizing:border-box}",
        ".mb-answer .mb-md-code{font-family:ui-monospace,monospace;font-size:13px;background:var(--mb-surface2);border:1px solid var(--mb-line);border-radius:6px;padding:0 5px;overflow-wrap:anywhere}",
        ".mb-answer .mb-md-table-wrap{overflow-x:auto;max-width:100%;min-width:0;margin:8px 0;border:1px solid var(--mb-line);border-radius:10px;background:var(--mb-surface);white-space:normal;-webkit-overflow-scrolling:touch;overscroll-behavior:contain;touch-action:pan-x pan-y;box-sizing:border-box}",
        ".mb-disclosure-stack{display:flex;flex-direction:column;gap:2px;width:100%;max-width:680px;min-width:0;box-sizing:border-box}",
        ".mb-side-drop{border:0;background:transparent;width:100%;min-width:0;box-sizing:border-box}",
        ".mb-side-drop>summary{cursor:pointer;list-style:none;padding:4px 8px;font-size:13px;color:var(--mb-ink2);font-weight:500;min-height:44px;display:flex;align-items:center;gap:8px;min-width:0;overflow-wrap:anywhere;border-radius:8px}",
        ".mb-outside{display:flex;width:fit-content;max-width:100%;margin-top:6px;align-items:center;gap:5px;font-size:11px;font-weight:600;color:var(--mb-ink2);background:var(--mb-surface2);border:1px solid var(--mb-line);border-radius:99px;padding:2.5px 9px;white-space:normal;overflow-wrap:anywhere;align-self:flex-start;box-sizing:border-box}",
        ".mb-stopped-label{display:flex;width:fit-content;max-width:100%;margin-top:6px;align-items:center;gap:5px;font-size:11px;font-weight:600;color:var(--mb-danger);background:var(--mb-danger-soft);border:1px solid var(--mb-line);border-radius:99px;padding:2.5px 9px;white-space:normal;overflow-wrap:anywhere;align-self:flex-start;box-sizing:border-box}",
        ".mb-settings-body{overflow-x:hidden;overflow-y:auto;padding:8px 16px 24px;min-width:0}",
        ".mb-sessions-list{overflow-x:hidden;overflow-y:auto;padding:2px 10px 14px;display:flex;flex-direction:column;gap:3px;min-width:0}",
    ]:
        assert needle in JS, needle
