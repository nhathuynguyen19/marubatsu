"""Regression: bo goc squircle/continuous curvature toan nut + vien thuoc.

Chu tich chi dao 20:58 15/12/2026 ap dung bo goc Apple squircle cho
tat ca loai nut va div vien thuoc toan UI Marubatsu, code nhanh rieng,
xem anh thuc te mobile/tablet/desktop truoc deploy.

Chuan code:
- Token dung chung trong tools/input.css (nguon sinh app.css):
  --mb-corner-smoothing 0.6 (60%), --mb-corner-shape
  superellipse(1.6), nested radius = outer - gap.
- corner-shape ap cho button, [role=button], input nut, link dang nut
  (rounded-*), va div/span/p vien thuoc (pill/chip/badge/toast/notify).
- border-radius hien co giu nguyen lam fallback: trinh duyet chua ho
  tro corner-shape (iOS Safari 15.8) bo qua khai bao la, van bo tron
  nhu cu, khong vo layout. Khong JS, khong thu vien, khong clip-path
  (khong cat vien/shadow/focus).
- Loai tru cham trang thai/avatar/spinner/progress tron that: chung
  khong phai nut/vien thuoc, giu tron.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
INPUT = (ROOT / "tools/input.css").read_text(encoding="utf-8")
APP = (ROOT / "frontend/assets/app.css").read_text(encoding="utf-8")


def _squircle_block(source=INPUT):
    match = re.search(
        r"/\* SQUIRCLE-BEGIN \*/(.*?)/\* SQUIRCLE-END \*/", source, re.S)
    assert match, "missing squircle block in tools/input.css"
    return match.group(1)


def test_corner_tokens_smoothing_and_nested_radius():
    block = _squircle_block()
    assert "--mb-corner-smoothing: 0.6" in block
    assert "--mb-corner-shape: superellipse(1.6)" in block
    # Nested radius = outer - gap (bo trong nho hon bo ngoai dung khoang cach).
    assert ("--mb-radius-nested: max(0px, calc(var(--mb-radius-outer, 22px)"
            " - var(--mb-radius-gap, 6px)))" in block)
    assert "--mb-radius-pill: 999px" in block


def test_all_button_types_get_squircle():
    block = _squircle_block()
    for selector in (
        "button",
        "[role=\"button\"]",
        "input[type=\"button\"]",
        "input[type=\"submit\"]",
        "input[type=\"reset\"]",
        "summary",
    ):
        assert selector in block, selector
    # Link dang nut (rounded-* / *-btn) cung la nut tren giao dien.
    assert "a[class*=\"rounded-\"]" in block
    assert "a[class*=\"-btn\"]" in block
    assert "corner-shape: squircle" in block
    assert "corner-shape: var(--mb-corner-shape)" in block


def test_pill_divs_get_squircle():
    block = _squircle_block()
    for selector in (
        "[class*=\"-pill\"]",
        "[class*=\"-chip\"]",
        "[class*=\"-badge\"]",
        "[class*=\"-toast\"]",
        ".mb-notify-pill",
        ".mb-suggestion-chip",
        ".mb-retry",
        "[data-notify-dismissible]",
        "#feedbackContextChip",
    ):
        assert selector in block, selector


def test_circular_non_buttons_stay_round():
    block = _squircle_block()
    # Cham trang thai/avatar/spinner/progress khong phai nut/vien thuoc:
    # phai co rule tra ve round rieng, thang rule chung.
    assert "corner-shape: round" in block
    for selector in (".mb-notify-x::before",):
        assert selector in block, selector
    # Khong ap squircle len moi div/span rounded-full (dot/avatar/progress):
    # kiem dong selector that, khong tinh chu trong comment.
    code = re.sub(r"/\*.*?\*/", "", block, flags=re.S)
    assert ".rounded-full" not in code
    assert "div[class" not in code


def test_fallback_keeps_border_radius_no_clip_no_js():
    block = _squircle_block()
    # Fallback iOS Safari 15.8: chi khai bao corner-shape (bi bo qua),
    # khong ghi de border-radius cua tung nut, khong clip-path/mask cat
    # vien/shadow/focus, khong can JS ve lai khi resize.
    code = re.sub(r"/\*.*?\*/", "", block, flags=re.S)
    assert "clip-path" not in code
    assert "mask" not in code
    assert not re.search(r"(?<![-\w])border-radius\s*:", code)
    # app.css sinh ra phai chua block squircle (build tailwind tu input.css).
    assert "corner-shape" in APP
    assert "superellipse(1.6)" in APP
