"""Forced Colors (Windows High Contrast) toan frontend.

Khi bat che do tuong phan cao cua Windows, trinh duyet ep mau nen/chu
ve bang mau he thong va xoa box-shadow. Thanh phan chi dua vao nen mau
hoac bong do de bao trang thai se bien mat: o giay ke dong Ghi chep
focus chi co box-shadow + nen nhat (outline: none) nen focus vo hinh;
cham trang thai the hoc va doan thanh tien do chi co nen mau nen trang
tren trang; nut cham da chon / aria-pressed / aria-current / tab
aria-selected chi doi nen mau nen khong phan biet duoc muc dang chon;
switch chatbot num trang + bong do nen mat num. Khoa khoi
@media (forced-colors: active) dung mau he thong (Highlight/
HighlightText/CanvasText/ButtonText) va forced-color-adjust: none cho
mau ma hoa du lieu (cham trang thai, thanh tien do) trong ca
tools/input.css lan frontend/assets/app.css.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")


def _forced_block(css):
    m = re.search(r"@media \(forced-colors: active\) \{(.*?)\n\}", css, re.S)
    return m.group(1) if m else ""


def test_forced_colors_block_exists_in_both_css_sources():
    for rel in ("tools/input.css", "frontend/assets/app.css"):
        assert _forced_block(_read(rel)), rel


def test_paper_input_focus_visible_in_forced_colors():
    for rel in ("tools/input.css", "frontend/assets/app.css"):
        block = _forced_block(_read(rel))
        assert ".paper-lines input:focus" in block, rel
        assert re.search(r"\.paper-lines input:focus[^}]*outline:[^}]*Highlight", block), rel


def test_status_dot_and_progress_bars_keep_color_coding():
    for rel in ("tools/input.css", "frontend/assets/app.css"):
        block = _forced_block(_read(rel))
        assert ".status-dot" in block, rel
        for cls in (".bar-due", ".bar-waiting", ".bar-half", ".bar-known"):
            assert cls in block, (rel, cls)
        assert "forced-color-adjust: none" in block, rel


def test_selected_states_use_highlight_system_color():
    for rel in ("tools/input.css", "frontend/assets/app.css"):
        block = _forced_block(_read(rel))
        for sel in ('[aria-pressed="true"]', '[aria-current="page"]',
                    '[aria-selected="true"]', ".grade-selected"):
            assert sel in block, (rel, sel)
        assert "Highlight" in block and "HighlightText" in block, rel


def test_chatbot_switch_knob_visible_in_forced_colors():
    for rel in ("tools/input.css", "frontend/assets/app.css"):
        block = _forced_block(_read(rel))
        assert ".mb-switch input" in block, rel
        assert "ButtonText" in block, rel
