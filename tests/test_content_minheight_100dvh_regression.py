"""Regression: content cao toi thieu 100dvh (phuong an B).

Noi dung ngan van chiem tron chieu cao man hinh, footer nam duoi
header + 100dvh nen phai luot moi thay. Chatbot mobile toan man hinh
la ngoai le: giu height calc(100dvh - 66px) tren tabbar, khong bi
min-height day xuong sau tabbar.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT_CSS = (ROOT / "tools/input.css").read_text(encoding="utf-8")
APP_CSS = (ROOT / "frontend/assets/app.css").read_text(encoding="utf-8")
LAYOUT = (ROOT / "frontend/src/layout.html").read_text(encoding="utf-8")
LANDING = (ROOT / "frontend/src/layout-landing.html").read_text(encoding="utf-8")
CHATBOT = (ROOT / "frontend/src/content/chatbot/index.html").read_text(encoding="utf-8")


def test_content_main_min_height_100dvh_in_source_and_build():
    rule = "#content > main {\n  min-height: 100dvh;\n}"
    assert rule in INPUT_CSS
    assert rule in APP_CSS


def test_layout_content_section_wraps_page_main_before_footer():
    for layout in (LAYOUT, LANDING):
        assert '<section id="content" style="display:contents">' in layout
        assert layout.index('id="content"') < layout.index("@@FOOTER@@")


def test_chatbot_mobile_fullscreen_exception_keeps_tabbar_height():
    exception = (
        "@media (max-width: 767px) {\n"
        "  #content > main.mb-chat-page {\n"
        "    min-height: 0;\n"
        "  }\n"
        "}"
    )
    assert exception in INPUT_CSS
    assert exception in APP_CSS
    assert "height: calc(100dvh - 66px);" in CHATBOT
