"""Regression Non-text Contrast WCAG 1.4.11 (ra 16/12/2026).

Bien o nhap phai nhan dien duoc: vien >= 3:1 voi nen ke. Loi that ra
DOM 21 trang sang/toi: 34/34 o nhap hien hinh vien border-gray-200
(1,24:1 tren trang) / dark:border-white/10 (1,34:1 tren the toi), nen
rieng cung gan nen ke (1,0-1,13:1) nen bien o gan nhu khong thay.
Sua bang lop CSS toan cuc cuoi tools/input.css mirror sang
frontend/assets/app.css (khong chay tailwind, nhu reduced-motion):
vien o nhap/select/textarea + khung tim Kien thuc nen #6B7280 sang
(4,83:1 tren trang, 4,63:1 tren gray-50) / #9CA3AF toi (6,7:1 tren
#1C1C1E). Giu vien focus thuong hieu va trang thai loi aria-invalid.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
START = "/* NON-TEXT-CONTRAST-START */"
END = "/* NON-TEXT-CONTRAST-END */"


def _block(rel):
    text = (ROOT / rel).read_text(encoding="utf-8")
    assert START in text and END in text, f"{rel} thieu lop 1.4.11"
    return text.split(START)[1].split(END)[0]


def _lum(hex_color):
    channels = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    channels = [v / 12.92 if v <= 0.03928
                else ((v + 0.055) / 1.055) ** 2.4 for v in channels]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def _ratio(fg, bg):
    l1, l2 = _lum(fg), _lum(bg)
    return (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)


def test_global_layer_mirrored_input_and_app_css():
    assert _block("tools/input.css") == _block("frontend/assets/app.css")


def test_form_control_border_colors_meet_3_to_1():
    block = _block("tools/input.css")
    light = re.search(r"(?<!\.dark )input[^{]*\{[^}]*border-color:\s*(#[0-9A-Fa-f]{6})",
                      block)
    dark = re.search(r"\.dark input[^{]*\{[^}]*border-color:\s*(#[0-9A-Fa-f]{6})",
                     block)
    assert light and dark, "thieu mau vien sang/toi cho o nhap"
    assert _ratio(light.group(1), "#FFFFFF") >= 3
    assert _ratio(light.group(1), "#F9FAFB") >= 3
    assert _ratio(dark.group(1), "#1C1C1E") >= 3
    assert _ratio(dark.group(1), "#111111") >= 3


def test_selectors_cover_controls_and_preserve_focus_error():
    block = _block("tools/input.css")
    for needle in ("input", "select", "textarea", ".foundations-search"):
        assert needle in block, f"lop 1.4.11 thieu {needle}"
    # Khong de vien focus thuong hieu / loi aria-invalid / o khong vien
    # trong khung giay (border-0) / checkbox-radio-range native.
    for needle in (":not(:focus)", ':not([aria-invalid="true"])',
                   ":not(.border-0)", ':not([type="checkbox"])',
                   ':not([type="radio"])', ':not([type="range"])'):
        assert needle in block, f"lop 1.4.11 thieu loai tru {needle}"


def test_dark_rule_scoped_to_dark_theme():
    block = _block("tools/input.css")
    assert ".dark input" in block and ".dark select" in block
    assert ".dark textarea" in block
