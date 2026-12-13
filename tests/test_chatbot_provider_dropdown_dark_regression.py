"""Regression dropdown Nha cung cap chatbot dark mode (14/12/2026).

Loi cu: select background:transparent, khong color-scheme, option khong
nen/chu rieng -> dark mode popup native nen trang, chu option thua ke
trang (#F5F5F5) nen cac lua chon chua chon khong doc duoc.
Exact-sequence: mo Cai dat dark -> mo dropdown -> option doc duoc,
option dang chon (checked) noi nen brand, hover/focus select ro.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def test_dark_select_color_scheme_and_opaque_bg():
    assert ".dark #mbChatPanel .mb-field select{background:#1C1C1E;color:#F5F5F5;" \
           "border-color:#2A2A2A;color-scheme:dark}" in SRC


def test_dark_option_readable_and_checked_distinct():
    assert ".dark .mb-field select option{background:#1C1C1E;color:#F5F5F5}" in SRC
    assert ".dark .mb-field select option:checked{background:#2F4B7C;color:#fff" in SRC
    assert ".dark .mb-field select option:hover{background:#26344D}" in SRC


def test_select_hover_focus_states_both_themes():
    assert "#mbChatPanel .mb-field select:hover{border-color:#4A6FA5}" in SRC
    assert "#mbChatPanel .mb-field select:focus{outline:2px solid #2F4B7C" in SRC
    assert ".dark #mbChatPanel .mb-field select:hover{border-color:#4A6FA5;background:#262626}" in SRC
    assert ".dark #mbChatPanel .mb-field select:focus{outline-color:#8AA6D6" in SRC


def test_light_select_option_checked():
    assert "#mbChatPanel .mb-field select{background:#fff;color:#1A1A1A;color-scheme:light" in SRC
    assert ".mb-field select option{background:#fff;color:#1A1A1A}" in SRC
    assert ".mb-field select option:checked{background:#DCE4F0;color:#243A61" in SRC
