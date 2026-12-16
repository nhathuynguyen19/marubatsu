"""Exact-sequence regression: tinh chinh margin/padding chatbot (15/12/2026).

Chu tich phan hoi sau #743: margin/padding chua dep, nut Settings co
vien khung vuong khong thich. Khoa thang khoang cach 4pt thong nhat:
gutter 16px tablet/desktop, 14px mobile; header/noi dung/goi y/composer/
sessions/settings can cung gutter; icon-btn (Settings, sessions, dong)
tron, khong vien/khung, chi icon gon, hover/active nhe, focus-visible ro,
vung cham 40px. Giu nguyen bottom sheet/panel 400x600/chuc nang.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def test_settings_icon_button_no_square_frame():
    # Icon-only tron, khong vien, khong bong, khong nen cung.
    assert (".mb-icon-btn{display:inline-flex;align-items:center;justify-content:center;"
            "gap:6px;width:40px;height:40px;min-width:40px;min-height:40px;padding:0;"
            "border:0;border-radius:999px;background:transparent;box-shadow:none;"
            "color:var(--mb-ink2);flex:none}") in JS
    assert ".mb-icon-btn:hover{background:var(--mb-surface2);color:var(--mb-ink)}" in JS
    assert ".mb-icon-btn:active{background:var(--mb-surface3);color:var(--mb-ink)}" in JS
    # Settings co class rieng, van aria/focus ro, khong khung vuong quay lai.
    assert "settingsBtn.className = 'mb-icon-btn mb-settings-btn'" in JS or \
        "el('button', 'mb-icon-btn mb-settings-btn')" in JS
    assert ".mb-settings-btn{border:0;background:transparent;box-shadow:none}" in JS
    assert "settingsBtn.setAttribute('aria-label', 'Cài đặt chatbot')" in JS
    assert "settingsBtn.setAttribute('aria-expanded', 'false')" in JS
    assert "#mbChatPanel button:focus-visible" in JS
    assert "outline:2px solid var(--mb-accent);outline-offset:2px" in JS
    # Khong con bo goc vuong 10px cho icon-btn.
    assert ".mb-icon-btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;min-width:40px;min-height:40px;padding:6px 8px;border-radius:10px" not in JS


def test_spacing_scale_gutter_aligned():
    for needle in [
        # Header: desktop/tablet 10/12 gap8 (panel gon 10 gap6), mobile 8 gap5, handle 26.
        ".mb-topbar{display:flex;align-items:center;gap:8px;padding:10px 12px",
        ".mb-topbar{touch-action:none;padding:8px;gap:5px}",
        "height:26px;flex:none;background:var(--mb-surface);border-radius:24px 24px 0 0",
        ".mb-brand{display:flex;align-items:center;gap:10px",
        # Noi dung: gutter 16 panel, 14 mobile, thoang tren/duoi.
        ".mb-chat-inner{max-width:780px;margin:0 auto;padding:20px 16px 12px",
        ".mb-chat-inner{max-width:none;padding:18px 16px 12px}",
        ".mb-chat-inner{max-width:none;padding:16px 14px 10px;gap:16px}",
        # Composer/goi y cung gutter noi dung.
        ".mb-composer-wrap{border-top:1px solid var(--mb-line);background:var(--mb-surface);padding:12px 16px;min-width:0;max-width:100%;box-sizing:border-box}",
        ".mb-suggestions{max-width:780px;margin:0 auto 10px;display:flex;align-items:center;gap:6px;min-width:0;position:relative}",
        ".mb-composer{max-width:780px;margin:0 auto;display:flex;gap:10px;align-items:flex-end;min-width:0}",
        ".mb-composer-note{max-width:780px;margin:8px auto 0",
        "border-radius:18px;padding:10px 14px",
        # Sessions: head/new/foot gutter 16, list 10 + item 12 can le chu.
        ".mb-sessions-head{display:flex;align-items:center;justify-content:space-between;padding:16px 16px 10px}",
        ".mb-sessions-new{padding:0 16px 12px}",
        ".mb-sessions-list{overflow-x:hidden;overflow-y:auto;padding:2px 10px 14px;display:flex;flex-direction:column;gap:3px;min-width:0}",
        ".mb-sess{display:flex;align-items:flex-start;gap:6px;width:100%;text-align:left;padding:10px 12px;border-radius:12px",
        ".mb-sessions-foot{padding:12px 16px",
        ".mb-sessions-head{padding:18px 16px 10px}",
        # Settings: head/body gutter 16, group thoang 16.
        ".mb-settings-head{display:flex;align-items:center;justify-content:space-between;padding:16px 16px 12px",
        ".mb-settings-body{overflow-x:hidden;overflow-y:auto;padding:8px 16px 24px;min-width:0}",
        ".mb-set-group{padding:16px 0;",
        # Mobile composer gutter 14 + safe-area.
        ".mb-composer-wrap{padding:12px 14px calc(12px + env(safe-area-inset-bottom,0px))}",
    ]:
        assert needle in JS, needle


def test_keep_sheet_panel_and_suggestion_pill_geometry():
    # Khong doi hinh hoc da chot: sheet 84dvh, panel 400x600, vien thuoc goi y.
    assert "height:84dvh" in JS
    assert "width:clamp(360px,calc(100vw - 32px),400px);height:min(600px,calc(100dvh - 32px))" in JS
    assert "min-height:28px" in JS and "padding:3px 12px" in JS
    assert "font-size:11.5px;font-style:italic" in JS
    assert "(?<=" not in JS and "(?<!" not in JS
