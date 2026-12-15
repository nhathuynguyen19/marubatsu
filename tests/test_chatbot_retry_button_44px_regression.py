"""Regression: nut Thu lai chatbot phai dat vung cham toi thieu 44px.

Bao cao UI retry 15:51 15/12/2026: nut `.mb-btn.sm.mb-retry` cao
36px (`.mb-btn{min-height:36px}`, `.mb-btn.sm` chi doi padding/font,
`.mb-retry` chi co margin-top), duoi chuan cham 44px. Sua CSS toi
thieu rieng cho `.mb-retry`, khong doi hanh vi retry.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def _rule(selector):
    match = re.search(re.escape(selector) + r"\{([^}]*)\}", SRC)
    assert match, f"missing CSS rule {selector}"
    return match.group(1)


def _min_height_px(rule):
    match = re.search(r"min-height\s*:\s*([0-9]+(?:\.[0-9]+)?)px", rule)
    return float(match.group(1)) if match else None


def test_retry_button_min_height_at_least_44px():
    # Nut retry dung ca ba class; rule rieng .mb-retry phai nang
    # min-height len >= 44px de thang .mb-btn{min-height:36px}.
    assert "'mb-btn sm mb-retry'" in SRC
    retry_min_height = _min_height_px(_rule(".mb-retry"))
    assert retry_min_height is not None, ".mb-retry missing min-height"
    assert retry_min_height >= 44


def test_retry_behavior_markers_unchanged():
    body = SRC.split("function showAskError")[1].split("function renderPartial")[0]
    assert "toolHits: hits" in body
    assert "Đang thử lại…" in body
    assert "if (accepted) bubble.remove();" in body
