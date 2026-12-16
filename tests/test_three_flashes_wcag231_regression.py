"""WCAG 2.3.1 Three Flashes or Below Threshold.

Trang khong duoc chua noi dung nhap nhay hon 3 lan trong 1 giay
(cap thay doi do choi nguoc nhau) neu vuot nguong an toan. Ra
16/12/2026: khong co bug that.

- Moi animation lap vo han (spinner xoay, pulse/shimmer do mo,
  hanh trinh Gioi thieu 7s) deu co chu ky >= 0.7s, tuc toi da
  ~1.4 chu ky/giay, duoi nguong 3 lan/giay. Animation mot lan
  (rsRise .22s, mbSheetIn .28s) khong lap nen khong thanh nhap nhay.
- Khoi prefers-reduced-motion rut animation-duration xuong
  0.01ms nhung kem animation-iteration-count: 1, chi ket thuc
  ngay chu khong lap nhanh.
- Hai setInterval 250ms duy nhat la polling khong bat/tat hien
  thi: dem nguoc cooldown nut Tai lai Xep hang (chu doi 1 lan/giay)
  va cho khoa phien auth.js; con lai >= 500ms. Khong <video>/autoplay.
- Media dong duy nhat la 2 GIF linh vat chatbot 96x96: do tung
  khung (Pillow, ngoai CI) do choi trung binh dao dong toi da
  0.002 (nguong nhap nhay chung 0.10) nen chuyen dong muot,
  khong nhap nhay. Khoa danh muc media dong de GIF/video moi
  bat buoc ra lai thay vi troi vao im lang.

Khoa chong troi.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HASHED = re.compile(r"\.[0-9a-f]{10,}\.js$")
# 3 lan/giay => chu ky lap phai >= 334ms; giu bien an toan 340ms.
MIN_LOOP_MS = 340

ANIM_DECL = re.compile(r"animation\s*:\s*([^;\"'}]+)")
DURATION = re.compile(r"(\d*\.?\d+)\s*(ms|s)\b")
INTERVAL_MS = re.compile(r"\}\s*,\s*(\d+)\s*\)")
# Polling 250ms da ra: khong bat/tat hien thi, khong doi do choi.
KNOWN_FAST_POLLING = {
    "frontend/src/content/ranking/index.html",
    "frontend/assets/auth.js",
}


def _sources():
    src = list((ROOT / "frontend/src").rglob("*.html"))
    src += [p for p in (ROOT / "frontend/assets").glob("*.js")
            if not HASHED.search(p.name) and ".min." not in p.name]
    src.append(ROOT / "tools/input.css")
    return src


def _read(p):
    return p.read_text(encoding="utf-8", errors="ignore")


def test_no_infinite_animation_faster_than_three_per_second():
    offenders = []
    for p in _sources():
        for m in ANIM_DECL.finditer(_read(p)):
            decl = m.group(1)
            if "infinite" not in decl:
                continue
            d = DURATION.search(decl)
            assert d, (str(p.relative_to(ROOT)), decl)
            ms = float(d.group(1)) * (1 if d.group(2) == "ms" else 1000)
            if ms < MIN_LOOP_MS:
                offenders.append(
                    (str(p.relative_to(ROOT)), decl.strip(), ms))
    assert offenders == []


def test_reduced_motion_short_duration_never_loops():
    # Rut duration ve 0.01ms chi an toan khi iteration-count = 1
    # nam cung khoi; neu ai bo dong iteration, animation se lap
    # nhanh thanh nhap nhay.
    css = _read(ROOT / "tools/input.css")
    i = css.find("animation-duration: 0.01ms")
    assert i >= 0
    block = css[i:i + 400]
    assert "animation-iteration-count: 1" in block


def test_no_fast_interval_or_autoplay_video():
    offenders = []
    for p in _sources():
        text = _read(p)
        rel = str(p.relative_to(ROOT))
        for m in re.finditer(r"setInterval\s*\(", text):
            seg = text[m.start():m.start() + 1200]
            mm = INTERVAL_MS.search(seg)
            if (mm and int(mm.group(1)) < MIN_LOOP_MS
                    and rel not in KNOWN_FAST_POLLING):
                offenders.append((rel, mm.group(1)))
        if re.search(r"<video\b|\bautoplay\b", text, re.I):
            offenders.append((rel, "video/autoplay"))
    assert offenders == []


def test_animated_media_inventory_is_only_mascot_gifs():
    media = sorted(
        str(p.relative_to(ROOT))
        for ext in ("*.gif", "*.mp4", "*.webm", "*.apng")
        for p in (ROOT / "frontend").rglob(ext))
    assert media == [
        "frontend/assets/img/chatbot-mascot-idle.gif",
        "frontend/assets/img/chatbot-mascot-working.gif",
    ]


def test_no_blink_or_flash_keyframes():
    offenders = []
    for p in _sources():
        for name in re.findall(r"@keyframes\s+([A-Za-z0-9_-]+)", _read(p)):
            if re.search(r"blink|flash|strobe", name, re.I):
                offenders.append((str(p.relative_to(ROOT)), name))
    assert offenders == []
