"""Regression: bo goc squircle/continuous curvature toan nut + vien thuoc.

Chu tich chi dao 20:58 15/12/2026 ap dung bo goc Apple squircle cho
tat ca loai nut va div vien thuoc toan UI Marubatsu, code nhanh rieng,
xem anh thuc te mobile/tablet/desktop truoc deploy.

Chuan code:
- Token dung chung trong tools/input.css (nguon sinh app.css):
  --mb-corner-smoothing 0.6 (60%), --mb-corner-shape
  superellipse(1.6), nested radius = outer - gap.
- corner-shape ap toan UI qua selector pho quat * + ::before/::after:
  chi tac dong noi da co border-radius (nut, vien thuoc, dropdown,
  div, card, modal/dialog/sheet/panel, input/select/textarea, menu,
  listbox, bang, anh bo goc); phan tu vuong goc radius 0 khong doi.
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
    # Gap long nhau theo luoi 8pt: mac dinh 8px.
    assert ("--mb-radius-nested: max(0px, calc(var(--mb-radius-outer, 22px)"
            " - var(--mb-radius-gap, 8px)))" in block)
    assert "--mb-radius-pill: 999px" in block


def test_all_button_types_get_squircle():
    block = _squircle_block()
    code = re.sub(r"/\*.*?\*/", "", block, flags=re.S)
    # Selector pho quat phu moi loai nut/link dang nut hien tai + tuong lai.
    assert re.search(r"(?m)^\*,\s*$", code)
    assert "*::before" in code
    assert "*::after" in code
    assert "corner-shape: squircle" in block
    assert "corner-shape: var(--mb-corner-shape)" in block


def test_dropdown_div_card_modal_input_get_squircle():
    block = _squircle_block()
    code = re.sub(r"/\*.*?\*/", "", block, flags=re.S)
    # Pho quat * la co che phu dropdown/div/card/modal/input/select/
    # textarea/menu/listbox/dialog ma khong liet ke sot selector.
    assert re.search(r"(?m)^\*,\s*$", code)
    for named in ("dropdown", "card", "modal", "input"):
        assert named in block, named


def test_pill_divs_get_squircle():
    block = _squircle_block()
    # Vien thuoc nam trong pho quat *; comment phai neu ro pham vi.
    for named in ("pill", "chip", "badge", "toast", "notify"):
        assert named in block, named


def test_circular_non_buttons_stay_round():
    block = _squircle_block()
    # Cham trang thai/avatar/spinner/progress khong phai nut/vien thuoc:
    # phai co rule tra ve round rieng, thang rule chung.
    assert "corner-shape: round" in block
    for selector in (
        ".mb-notify-x::before",
        ".mb-switch input::after",
        ".mb-disclosure .pulse",
        "#syncPendingDot",
        "[class*=\"avatar\"]",
        "#avatarBtn",
        "#avatarBig",
        ".rk-av",
        "[class*=\"spinner\"]",
        "[class*=\"animate-spin\"]",
        ".row-spinner::before",
        "[role=\"progressbar\"]",
    ):
        assert selector in block, selector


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


def _spacing_block(source=INPUT):
    match = re.search(
        r"/\* SPACING-8PT-BEGIN \*/(.*?)/\* SPACING-8PT-END \*/",
        source, re.S)
    assert match, "missing 8pt spacing block in tools/input.css"
    return match.group(1)


def test_spacing_8pt_grid_tokens():
    block = _spacing_block()
    # Luoi 8pt, buoc nua 4pt: token so = bac Tailwind (x4px) quen thuoc,
    # bac chan la boi so 8 day du, bac le la nua buoc 4px.
    expected = {
        "--mb-space-unit": "8px",
        "--mb-space-0": "0",
        "--mb-space-1": "4px",
        "--mb-space-2": "8px",
        "--mb-space-3": "12px",
        "--mb-space-4": "16px",
        "--mb-space-5": "20px",
        "--mb-space-6": "24px",
        "--mb-space-8": "32px",
        "--mb-space-10": "40px",
        "--mb-space-12": "48px",
        "--mb-space-16": "64px",
        "--mb-space-20": "80px",
        "--mb-space-24": "96px",
    }
    for name, value in expected.items():
        assert f"{name}: {value};" in block, name
        if value.endswith("px"):
            assert int(value[:-2]) % 4 == 0, name


def test_spacing_semantic_margin_padding_tokens():
    block = _spacing_block()
    for name in (
        "--mb-pad-control-x",
        "--mb-pad-control-y",
        "--mb-pad-card",
        "--mb-pad-card-lg",
        "--mb-pad-modal",
        "--mb-pad-page-x",
        "--mb-gap-control",
        "--mb-gap-section",
        "--mb-margin-block",
        "--mb-margin-section",
    ):
        assert name + ":" in block, name
    # Token ngu nghia phai tro ve thang luoi, khong so le rieng.
    for decl in re.findall(r"--mb-(?:pad|gap|margin)-[\w-]+:\s*([^;]+);",
                           block):
        assert "var(--mb-space-" in decl, decl
    for cls in (".mb-pad-card", ".mb-pad-modal", ".mb-pad-control",
                ".mb-gap-control"):
        assert cls in block, cls
    # app.css phai chua cung block (dong bo tay nhu squircle).
    assert "SPACING-8PT-BEGIN" in APP
    assert "--mb-space-unit: 8px" in APP
