"""Regression: nut Thu lai chatbot khop vien thuoc goi y, mot hang.

Chu tich phan hoi 20:32 15/12/2026: chieu cao 44px cua #903 xau,
phai nhu vien thuoc goi y (.mb-suggestion-chip: min-height 28px,
padding 3px 12px, chu 11.5px, radius 999px). Vung cham mo rong vo
hinh bang ::after thay vi phinh chieu cao thi giac. Mobile nut mot
hang, khong co thanh hai hang (white-space:nowrap, flex:none).
Khong doi hanh vi retry.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def _rule(selector):
    match = re.search(re.escape(selector) + r"\{([^}]*)\}", SRC)
    assert match, f"missing CSS rule {selector}"
    return match.group(1)


def _decl(rule, prop):
    match = re.search(re.escape(prop) + r"\s*:\s*([^;]+)", rule)
    return match.group(1).strip() if match else None


def test_retry_visual_matches_suggestion_chip():
    assert "'mb-btn sm mb-retry'" in SRC
    chip = _rule("#mbChatPanel .mb-suggestion-chip")
    retry = _rule("#mbChatPanel .mb-retry")
    for prop in ("min-height", "padding", "font-size", "border-radius"):
        assert _decl(retry, prop) == _decl(chip, prop), (
            f".mb-retry {prop}={_decl(retry, prop)} != chip "
            f"{_decl(chip, prop)}")
    assert _decl(retry, "min-height") == "28px"


def test_retry_one_row_no_wrap():
    retry = _rule("#mbChatPanel .mb-retry")
    assert _decl(retry, "white-space") == "nowrap"
    assert _decl(retry, "flex") == "none"
    assert _decl(retry, "width") == "auto"


def test_retry_touch_area_expanded_invisibly():
    after = _rule("#mbChatPanel .mb-retry::after")
    assert 'content:""' in after.replace(" ", "")
    inset = _decl(after, "inset")
    assert inset is not None
    top = inset.split()[0]
    assert top.startswith("-") and float(top[1:-2]) >= 8
    assert _decl(_rule("#mbChatPanel .mb-retry"), "position") == "relative"


def test_retry_behavior_markers_unchanged():
    body = SRC.split("function showAskError")[1].split("function renderPartial")[0]
    assert "toolHits: hits" in body
    assert "Đang thử lại…" in body
    assert "if (accepted) bubble.remove();" in body
