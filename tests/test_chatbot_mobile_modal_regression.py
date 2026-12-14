"""Regression: chatbot mobile la modal phu content (Chu tich 10:04 14/12).

Bam tab Chatbot o mobile mo modal, khong chuyen sang tab Chatbot;
content duoi giu tab/trang thai/scroll, dong ve dung cho. Back dong
modal, Forward mo lai; deep link /chatbot mo thang modal.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def test_mobile_panel_is_fixed_modal_above_tabbar():
    assert "#mbChatPanel.mb-chat-mobile-modal{position:fixed" in JS
    assert "bottom:66px" in JS
    assert "#mbChatPanel.mb-chat-mobile-modal .mb-chat-close{display:inline-flex}" in JS
    assert "body.mb-chat-modal-open{overflow:hidden}" in JS


def test_mobile_panel_not_mounted_into_chatbot_tab():
    # Panel mobile o body dang modal; mount chi la dau hieu deep link.
    assert "els.panel.classList.add('mb-chat-mobile-modal')" in JS
    assert "mount.appendChild(els.panel)" not in JS
    assert "modalDeepLink = true" in JS


def test_tab_click_intercepted_before_tab_shell():
    assert "if (path === '/chatbot' && !url.search && !url.hash)" in JS
    assert "e.preventDefault();" in JS
    assert "openMobileModal(true)" in JS
    # Bam tab khac khi modal mo thi dong modal, tab-shell chuyen tab.
    assert "closeMobileModalVisual(false)" in JS


def test_history_back_closes_forward_reopens_same_url():
    assert "history.pushState({ mbChatModal: true }" in JS
    assert "window.location.pathname + window.location.search" in JS
    assert "window.addEventListener('popstate'" in JS
    assert "e.state.mbChatModal" in JS
    assert "window.history.back()" in JS


def test_close_restores_title_and_scroll_and_aria():
    assert "modalReturn = { title: document.title, scrollY: window.scrollY || 0 }" in JS
    assert "window.scrollTo(0, ret.scrollY || 0)" in JS
    assert "tab.setAttribute('aria-expanded', mobileOpen ? 'true' : 'false')" in JS
    assert "els.panel.setAttribute('aria-modal'" in JS


def test_deep_link_close_goes_home_not_blank_page():
    assert "window.__marubatsuShell.go('/', true)" in JS
    assert "e.detail.view === '/chatbot'" in JS


def test_tablet_desktop_bubble_modal_unchanged():
    assert "#mbChatPanel.mb-chat-float{position:fixed" in JS
    assert "els.panel.classList.add('mb-chat-float')" in JS
    assert "bubble.addEventListener('click'" in JS


SHELL = (ROOT / "frontend/assets/tab-shell.js").read_text(encoding="utf-8")
CONTENT = (ROOT / "frontend/src/content/chatbot/index.html").read_text(encoding="utf-8")


def test_shell_never_switches_to_blank_chatbot_view_on_mobile():
    # chatbot.js vang/loi/cache lech: shell khong duoc go('/chatbot')
    # (content mount rong -> trang trang), phai tai lai chatbot roi mo modal.
    assert "function openChatbotMobileGuard" in SHELL
    assert "window.MarubatsuChatbot.openMobileModal(true)" in SHELL
    assert "retry" in SHELL and "chatbot" in SHELL
    assert "window.location.assign('/chatbot')" in SHELL


def test_deep_link_mount_has_visible_fallback_not_white():
    assert 'id="mbChatFallback"' in CONTENT
    assert "Đang tải chatbot" in CONTENT


def test_no_regex_lookbehind_breaks_safari_ios15():
    # iPhone 6s / iOS 15.8 / Safari 15.8 (Chu tich kiem 18:13 14/12):
    # regex lookbehind (?<=...) chi co tu Safari 16.4; mot literal
    # lookbehind lam SyntaxError ca file chatbot.js khi parse, panel
    # khong bao gio dung, bam Chatbot trang trang du guard #621.
    # Khoa: khong lookbehind trong JS cua doi (tru vendor .min.js).
    import re

    offenders = []
    for path in sorted((ROOT / "frontend/assets").glob("*.js")):
        if path.name.endswith(".min.js"):
            continue
        if re.search(r"\.[0-9a-f]{12}\.js$", path.name):
            continue  # ban generated hash, sinh lai tu source
        if re.search(r"\(\?<[=!]", path.read_text(encoding="utf-8")):
            offenders.append(path.name)
    assert offenders == [], f"lookbehind pha Safari iOS 15: {offenders}"
