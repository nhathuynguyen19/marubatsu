"""WCAG 1.4.13 Content on Hover or Focus — tooltip dan chung chatbot.

Exact-sequence: hover/focus marker -> tooltip hien -> re chuot vao
tooltip doc duoc (khong mat hover qua khe 5px) -> Escape tat rieng
tooltip, giu focus, khong dong panel -> roi hover/focus roi vao lai
tooltip hien sach. Tap mobile mo tip-open -> Escape chi dong tooltip.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def test_tooltip_is_hoverable_across_the_gap():
    # Tooltip dang hien phai nhan pointer de re vao doc/chon chu,
    # va co cau noi phu khe 5px giua marker va tooltip.
    visible = SRC[SRC.index(".mb-cite-wrap:hover .mb-cite-tip"):]
    visible = visible[:visible.index("\n")]
    assert "pointer-events:auto" in visible
    assert ".mb-cite-tip::after" in SRC
    bridge = SRC[SRC.index(".mb-cite-tip::after"):]
    bridge = bridge[:bridge.index("\n")]
    assert "top:100%" in bridge and "height:5px" in bridge


def test_escape_dismisses_tooltip_without_closing_panel():
    marker = SRC[SRC.index("function citeMarker"):]
    marker = marker[:marker.index("function buildCiteMarkers")]
    # Escape tren marker: tat tooltip, chan handler toan cuc dong panel.
    assert "tip-dismissed" in marker
    assert "e.key !== 'Escape'" in marker or 'e.key === \'Escape\'' in marker
    assert "stopPropagation" in marker
    # CSS dismissed thang hover/focus-within.
    assert ".mb-cite-wrap.tip-dismissed .mb-cite-tip" in SRC
    dismissed = SRC[SRC.index(".mb-cite-wrap.tip-dismissed .mb-cite-tip"):]
    dismissed = dismissed[:dismissed.index("\n")]
    assert "opacity:0" in dismissed and "visibility:hidden" in dismissed


def test_dismissed_resets_after_leaving_hover_and_focus():
    marker = SRC[SRC.index("function citeMarker"):]
    marker = marker[:marker.index("function buildCiteMarkers")]
    assert "mouseleave" in marker
    assert "focusout" in marker
    assert marker.count("tip-dismissed") >= 3  # them + 2 duong reset


def test_global_escape_closes_open_tip_only_first():
    handler = SRC[SRC.index("document.addEventListener('keydown'"):]
    handler = handler[:handler.index("document.addEventListener('click'")]
    # Tip-open dang mo: Escape chi dong tooltip roi dung, khong dong
    # tiep settings/sidebar/panel trong cung mot lan bam.
    assert "closeCiteTips(null)" in handler
    after = handler[handler.index("closeCiteTips(null)"):]
    assert "return" in after.split("deleteModal")[0]
