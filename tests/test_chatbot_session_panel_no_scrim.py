"""Regression: panel Phien tro chuyen tablet khong che toi (11:01 14/12).

Chu tich bao anh tablet: mo tab Phien tro chuyen thi nen sau bi che
toi kha xau; yeu cau khong che toi, chi do bong panel nhu bam nut
setting. Giu nguyen mo/dong, doi ten, xoa phien, bam ngoai va Escape.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def test_session_panel_no_dark_scrim_only_shadow():
    # Lop che toi cu bien mat han; lop ngoai trong suot chi bat click.
    assert ".mb-scrim" not in JS
    assert (
        ".mb-sessions-outside{position:absolute;inset:0;"
        "background:transparent;z-index:45;display:none}"
    ) in JS
    assert ".mb-sessions-outside.on{display:block}" in JS
    # Panel phien tablet do bong cung token voi panel setting.
    assert (
        ".mb-sessions{position:absolute;top:0;left:0;bottom:0;"
        "width:min(360px,86vw);display:none;box-shadow:var(--mb-shadow)}"
    ) in JS
    assert (
        ".mb-settings{position:absolute;top:0;right:0;bottom:0;"
        "width:min(400px,100vw);z-index:55;background:var(--mb-surface);"
        "border-left:1px solid var(--mb-line);box-shadow:var(--mb-shadow);"
    ) in JS


def test_session_panel_open_close_outside_escape_kept():
    # Tablet mo panel thi lop trong suot bat; desktop/mobile khong bat.
    assert (
        "els.sessionsOutside.classList.toggle('on', open && w >= 768)"
    ) in JS
    assert "els.sessionsOutside.classList.remove('on')" in JS
    assert (
        "sessionsOutside.addEventListener('click', "
        "function () { setSidebarOpen(false); });"
    ) in JS
    assert (
        "sessClose.addEventListener('click', "
        "function () { setSidebarOpen(false); });"
    ) in JS
    # Escape dong panel phien truoc khi dong chatbot.
    assert "if (state.sidebarOpen && (window.innerWidth || 0) < 1024)" in JS
    assert "setSidebarOpen(false); return;" in JS


def test_session_rename_delete_kept():
    for needle in [
        "mb-sess-rename",
        "state.renamingId = sess.id",
        "sess.title = input.value.trim()",
        "openDeleteSession(sess)",
        "closeDeleteSession()",
        "state.sessions = state.sessions.filter",
        "'Phiên trò chuyện'",
        "'Đóng danh sách phiên'",
    ]:
        assert needle in JS, needle
