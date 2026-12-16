"""Regression Label in Name WCAG 2.5.3 (ra 16/12/2026).

Phan tu tuong tac co chu nhin thay thi ten truy cap (aria-label) phai
chua dung chu nhin thay do, de nguoi dung dieu khien bang giong noi
noi dung chu tren man hinh la kich hoat duoc. Ra DOM that 22 trang x
390/1440 thay 3 cho dien dat lai khac chu nhin thay: link logo sidebar
(chu "Marubatsu まるばつ" nhung ten "Ve trang chu"), link logo landing
(thieu まるばつ), the tu #wordFace (goi y nhin thay bi dien dat lai).
O kana la luoi hang/cot co chu dich: aria-label chua kana + romaji
day du, khong doi thiet ke da duyet.
"""
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
FRONTEND = ROOT / "frontend"


def _norm(s):
    s = unicodedata.normalize("NFC", s or "").lower()
    s = re.sub(r"[^\w]+", " ", s, flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip()


def _aria_label(text, pattern):
    m = re.search(pattern, text)
    assert m, f"khong thay phan tu: {pattern}"
    a = re.search(r'aria-label="([^"]+)"', m.group(0))
    assert a, f"phan tu thieu aria-label: {m.group(0)[:160]}"
    return a.group(1)


def test_sidebar_logo_name_contains_visible_brand():
    sidebar = (SRC / "partials/sidebar.html").read_text(encoding="utf-8")
    name = _aria_label(sidebar, r'<a href="/"[^>]*>')
    assert _norm("Marubatsu まるばつ") in _norm(name), (
        f"ten truy cap logo sidebar phai chua chu nhin thay "
        f"'Marubatsu まるばつ': {name!r}")


def test_landing_logo_name_contains_visible_brand():
    landing = (SRC / "partials/header-landing.html").read_text(encoding="utf-8")
    name = _aria_label(landing, r'<a href="/"[^>]*>')
    assert _norm("Marubatsu · まるばつ") in _norm(name), (
        f"ten truy cap logo landing phai chua chu nhin thay "
        f"'Marubatsu · まるばつ': {name!r}")


def test_word_face_name_contains_visible_hint():
    study = (SRC / "content/study/index.html").read_text(encoding="utf-8")
    hint = re.search(r'id="cardFlipHintText">([^<]+)<', study)
    assert hint, "khong thay #cardFlipHintText"
    name = _aria_label(study, r'<div id="wordFace"[^>]*>')
    assert _norm(hint.group(1)) in _norm(name), (
        f"ten truy cap #wordFace phai chua goi y nhin thay "
        f"{hint.group(1)!r}: {name!r}")


def test_generated_pages_carry_fixed_names():
    # Generated phai khop source sau build (khong sua tay generated).
    home = (FRONTEND / "index.html").read_text(encoding="utf-8")
    assert 'aria-label="Marubatsu まるばつ — về trang chủ"' in home
    assert 'aria-label="Giữ thẻ để xem nhanh · Bấm để hiện/ẩn đáp án (thẻ từ)"' in home
    landing = (FRONTEND / "gioi-thieu.html").read_text(encoding="utf-8")
    assert 'aria-label="Marubatsu · まるばつ — về trang chủ"' in landing
