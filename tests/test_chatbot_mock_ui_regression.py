"""Regression ap mock chatbot kien truc moi tren nen dev #549.

Khoa hinh hoc mock + mau theme Marubatsu sang/toi/Minimal, sidebar
phien thu gon/mo, mobile tabbar/toan man hinh, tablet/PC bong bong
a dong + modal, dan chung rieng, khong vang lech cu.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")
BOTTOM = (ROOT / "frontend/src/partials/bottomnav.html").read_text(encoding="utf-8")
CONTENT = (ROOT / "frontend/src/content/chatbot/index.html").read_text(encoding="utf-8")


def test_mock_geometry_sidebar_chat_composer_settings():
    for needle in [
        ".mb-sessions{width:300px",
        "@media(min-width:1024px){#mbChatPanel.mb-sidebar-collapsed .mb-sessions{display:none}}",
        "width:min(360px,86vw)",
        ".mb-sessions{position:fixed;inset:0;width:100vw;height:100dvh",
        ".mb-chat-inner{max-width:780px;margin:0 auto;padding:18px 14px 10px",
        ".mb-chat-inner{max-width:720px;padding:18px 20px 10px}",
        ".mb-chat-inner{max-width:none;padding:14px 12px 8px;gap:16px}",
        ".mb-a-body{width:100%;max-width:680px",
        "max-width:min(85%,560px)",
        ".mb-bubble-user{max-width:92%}",
        "border-radius:18px 18px 4px 18px;padding:10px 14px",
        ".mb-composer{max-width:780px;margin:0 auto;display:flex;gap:8px",
        "max-height:120px",
        "padding:10px 14px",
        ".mb-send{width:44px;height:44px",
        ".mb-settings{position:absolute;top:0;right:0;bottom:0;width:min(400px,100vw)",
        ".mb-ctx-pop{position:absolute;top:calc(100% + 8px);right:10px;width:min(330px,calc(100vw - 20px))",
        ".mb-modal{background:var(--mb-surface);border-radius:16px;padding:20px;width:min(380px,100%)",
        ".mb-topbar{display:flex;align-items:center;gap:6px;padding:8px 10px",
        ".mb-ctx-ring{position:relative;width:34px;height:34px",
        "width:min(1180px,calc(100vw - 32px));height:min(860px,calc(100dvh - 32px))",
        "@media(max-width:560px)",
        ".mb-brand-txt{display:none}",
        ".mb-btn-new .lbl-short{display:inline}",
    ]:
        assert needle in JS, needle


def test_theme_tokens_dark_minimal_no_old_amber():
    for needle in [
        "--mb-accent:#2F4B7C",
        ".dark #mbChatPanel",
        "--mb-bg:#0F0F0F",
        "#mbChatPanel.mb-minimal",
        ".dark #mbChatPanel.mb-minimal",
        "study-minimal",
        "marubatsu-study-minimal-v1",
        "MutationObserver",
        "prefers-reduced-motion:reduce",
        "color-scheme:dark",
        ".dark #mbChatPanel .mb-field select",
    ]:
        assert needle in JS, needle
    assert "#D97706" not in JS
    assert "#B45309" not in JS
    assert "width:min(410px" not in JS


def test_orb_bubble_modal_sidebar_sessions_context():
    for needle in [
        "chatbot-mascot-idle.gif",
        "chatbot-mascot-working.gif",
        "is-processing",
        "is-new",
        "#mbChatBubble{position:fixed;right:24px;bottom:24px;width:48px;height:48px",
        "#mbChatModalScrim{position:fixed;inset:0",
        "modalScrim.addEventListener('click'",
        "setSidebarOpen",
        "mb-sess-rename",
        "openDeleteSession",
        "closeDeleteSession",
        "Đã tóm tắt phần cũ · Xem",
        "mb-summary-box",
        "usage.label",
        "Chưa biết giới hạn model nên chưa hiện phần trăm",
        "Đồng ý, bật Hỏi Marubatsu",
        "Dữ liệu cá nhân (mặc định tắt)",
        "Không gồm email, tên, API key",
        "mb-cite-markers",
        "Có kiến thức ngoài Marugoto",
    ]:
        assert needle in JS, needle
    assert "window.prompt" not in JS
    assert "window.alert" not in JS


def test_mobile_tabbar_chatbot_kana_in_study_menu():
    assert 'href="/chatbot" data-nav="chatbot"' in BOTTOM
    assert "mb-chat-tab" in BOTTOM
    assert "chatbot-mascot-idle.gif" in BOTTOM
    assert "mb-tab-new-badge" in BOTTOM
    assert "min-height:48px;min-width:44px" in BOTTOM
    # Reduced-motion: anh PNG tinh qua <picture> source (orbit da bo
    # hotfix Chu tich 22:17, khong con CSS animation orbit de tat).
    assert "(prefers-reduced-motion: reduce)" in BOTTOM
    assert "chatbot-mascot-idle-front.png" in BOTTOM
    assert "mb-orb-orbit" not in BOTTOM and "mb-orb-dot" not in BOTTOM
    # Bang chu cai van truy cap duoc trong menu Hoc.
    assert 'href="/kana" data-nav="kana"' in BOTTOM
    assert "Bảng chữ cái" in BOTTOM
    # Mobile chatbot toan man hinh tren tabbar.
    assert "height: calc(100dvh - 66px)" in CONTENT
    assert 'id="mbChatMount"' in CONTENT


def test_route_build_tab_shell_sw_chatbot():
    build = (ROOT / "tools/build-pages.py").read_text(encoding="utf-8")
    frontend = (ROOT / "app/frontend.py").read_text(encoding="utf-8")
    shell = (ROOT / "frontend/assets/tab-shell.js").read_text(encoding="utf-8")
    gensw = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
    assert "'chatbot': ('chatbot.html', 'chatbot')" in build
    assert "'chatbot', 'admin'" in build
    assert '"/chatbot": "chatbot.html"' in frontend
    assert "'/chatbot'" in shell and "'/chatbot': 'chatbot'" in shell
    assert "'/chatbot'" in gensw
    assert "content-only/chatbot.html" in gensw
