"""Regression ap mock chatbot kien truc moi tren nen dev #549.

Khoa hinh hoc mock + mau theme Marubatsu sang/toi/Minimal, sessions/settings overlay gon, mobile bong bong + bottom sheet,
tablet/PC panel gon 360-400 x <=600, dan chung rieng.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")
BOTTOM = (ROOT / "frontend/src/partials/bottomnav.html").read_text(encoding="utf-8")
CONTENT = (ROOT / "frontend/src/content/chatbot/index.html").read_text(encoding="utf-8")


def test_mock_geometry_sidebar_chat_composer_settings():
    for needle in [
        ".mb-sessions{position:absolute;top:0;left:0;bottom:0;width:min(340px,86%)",
        ".mb-sessions.open{display:flex}",
        "height:min(72dvh,640px)",
        "height:min(82dvh,720px)",
        ".mb-chat-inner{max-width:780px;margin:0 auto;padding:20px 16px 12px",
        ".mb-chat-inner{max-width:none;padding:18px 16px 12px}",
        ".mb-chat-inner{max-width:none;padding:16px 14px 10px;gap:16px}",
        ".mb-a-body{width:100%;max-width:680px",
        "max-width:min(85%,560px)",
        ".mb-bubble-user{max-width:92%}",
        "border-radius:18px 18px 4px 18px;padding:11px 15px",
        ".mb-composer{max-width:780px;margin:0 auto;display:flex;gap:10px",
        "max-height:120px",
        "padding:10px 14px",
        ".mb-send{width:44px;height:44px",
        ".mb-settings{position:absolute;top:0;right:0;bottom:0;width:min(400px,100%)",
        ".mb-ctx-pop{position:absolute;top:calc(100% + 8px);right:12px;width:min(330px,calc(100vw - 20px))",
        ".mb-modal{background:var(--mb-surface);border-radius:16px;padding:20px;width:min(380px,100%)",
        ".mb-topbar{display:flex;align-items:center;gap:8px;padding:10px 12px",
        ".mb-ctx-ring{position:relative;width:34px;height:34px",
        "width:clamp(360px,calc(100vw - 32px),400px);height:min(600px,calc(100dvh - 32px))",
        "@media(max-width:560px)",
        ".mb-brand-txt{max-width:92px}",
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
        "#mbChatBubble{position:fixed;right:16px;bottom:calc(76px + env(safe-area-inset-bottom,0px));width:54px;height:54px",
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


def test_mobile_tabbar_ranking_bubble_kana_in_study_menu():
    assert 'href="/ranking"' in BOTTOM and 'data-nav="ranking"' in BOTTOM
    assert 'data-nav="chatbot"' not in BOTTOM
    assert "mb-chat-tab" not in BOTTOM
    assert "mb-tab-new-badge" not in BOTTOM
    assert "mb-bubble-new-badge" in JS
    assert 'href="/kana"' in BOTTOM and 'data-nav="kana"' in BOTTOM
    assert "Bảng chữ cái" in BOTTOM
    # Mobile chatbot bottom sheet 84dvh tren tabbar.
    assert "height:84dvh" in JS
    assert "height: 84dvh" in CONTENT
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
