"""WCAG 2.1.4 Character Key Shortcuts.

Phim tat chi gom mot ky tu chu/so/dau cau khong duoc kich hoat ngoai
y muon (vi du dang go trong o tim kiem/chatbot lai nhay trang/cham tu).
Marubatsu khong co phim tat ky tu don toan cuc: chi Space kich hoat
thanh phan dang focus (the hoc/nut/tay nam), con lai la phim dieu
huong/Enter/Escape/Tab. Khoa chong troi de sau nay khong ai them
accesskey hay handler phim chu don ma khong co cach tat/remap.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEY_CMP = re.compile(r"""\.key\s*(?:===|!==|==)\s*(['\"])((?:(?!\1).)*)\1""")
HASHED = re.compile(r"\.[0-9a-f]{10,}\.js$")


def _sources():
    for p in (ROOT / "frontend/src").rglob("*"):
        if p.suffix in {".html", ".js"}:
            yield p
    for p in (ROOT / "frontend/assets").glob("*.js"):
        if HASHED.search(p.name) or ".min." in p.name:
            continue
        yield p


def test_no_accesskey_anywhere():
    offenders = [str(p.relative_to(ROOT)) for p in _sources()
                 if "accesskey" in p.read_text(encoding="utf-8", errors="ignore").lower()]
    assert offenders == []


def test_no_single_character_key_shortcut_except_space():
    offenders = []
    for p in _sources():
        text = p.read_text(encoding="utf-8", errors="ignore")
        for m in KEY_CMP.finditer(text):
            value = m.group(2)
            if len(value) == 1 and value != " ":
                offenders.append((str(p.relative_to(ROOT)), value))
    assert offenders == []


def test_space_activation_only_on_focused_element_not_document():
    # Handler Space phai gan tren phan tu cu the (the/nut/tay nam dang
    # focus), khong gan document/window de tranh kich hoat toan cuc.
    offenders = []
    for p in _sources():
        text = p.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"(document|window)\.addEventListener\(['\"]key(?:down|press|up)['\"]", text):
            window = text[m.start():m.start() + 600]
            if "=== ' '" in window or '=== " "' in window:
                offenders.append(str(p.relative_to(ROOT)))
    assert offenders == []


def test_no_legacy_keycode_character_shortcuts():
    # keyCode 229 (IME dang soan) trong chatbot la guard, khong phai
    # phim tat; cam cac ma ky tu in duoc khac.
    offenders = []
    for p in _sources():
        text = p.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"keyCode\s*(?:===|!==|==)\s*(\d+)", text):
            if m.group(1) != "229":
                offenders.append((str(p.relative_to(ROOT)), m.group(1)))
    assert offenders == []
