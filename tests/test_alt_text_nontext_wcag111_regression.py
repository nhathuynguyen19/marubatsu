"""Regression alt text / noi dung phi van ban WCAG 1.1.1 (ra 16/12/2026).

Ra toan frontend: anh thong tin co alt mo ta, anh trang tri alt rong,
svg trang tri (icon canh chu / trong nut-link da co nhan) phai
aria-hidden="true" + focusable="false" de cong nghe ho tro bo qua
(truoc day 225 svg tran, mot so trinh doc man hinh doc "image" thua),
svg thong tin (thu tu net kanji) giu role="img" + aria-label, canvas
o viet trong nut da co aria-label phai aria-hidden, emoji trang tri
canh chu (cup league) an khoi AT, logo trong link da co aria-label
dung alt rong tranh trung ten.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
ASSETS = ROOT / "frontend" / "assets"


def _source_files():
    files = [p for p in SRC.rglob("*") if p.is_file()]
    files += [p for p in ASSETS.glob("*.js")
              if not re.search(r"\.[0-9a-f]{12}\.js$", p.name)
              and "altcha" not in p.name]
    return files


def test_every_svg_decorative_hidden_or_labelled():
    bare = []
    for p in _source_files():
        text = p.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"<svg\b[^>]*>", text, re.S):
            tag = m.group(0)
            if 'aria-hidden="true"' in tag:
                assert 'focusable="false"' in tag, (
                    f"{p.relative_to(ROOT)}: svg aria-hidden thieu "
                    f'focusable="false": {tag[:120]}')
            elif 'role="img"' in tag:
                assert "aria-label" in tag, (
                    f"{p.relative_to(ROOT)}: svg role=img thieu aria-label")
            else:
                bare.append(f"{p.relative_to(ROOT)}: {tag[:120]}")
    assert not bare, "svg trang tri chua an khoi AT:\n" + "\n".join(bare[:20])


def test_every_img_has_alt_and_informative_alt_nonempty():
    for p in _source_files():
        text = p.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"<img\b[^>]*>", text, re.S):
            assert "alt=" in m.group(0), (
                f"{p.relative_to(ROOT)}: img thieu alt: {m.group(0)[:120]}")
    gt = (SRC / "content/gioi-thieu/index.html").read_text(encoding="utf-8")
    for name in ["gioi-thieu-the-hoc-viet.png", "gioi-thieu-the-hoc.png",
                 "gioi-thieu-ke-sach.png"]:
        m = re.search(r'<img src="assets/img/' + name + r'"[^>]*alt="([^"]+)"', gt)
        assert m and len(m.group(1)) > 30, f"{name} alt mo ta qua ngan/thieu"


def test_logo_in_labelled_link_alt_empty():
    for rel in ["partials/header.html", "partials/sidebar.html"]:
        text = (SRC / rel).read_text(encoding="utf-8")
        # Link logo co aria-label (sidebar chua chu nhin thay, WCAG 2.5.3).
        assert re.search(r'<a href="/" aria-label="[^"]*[Vv]ề trang chủ"', text), rel
        assert '<img src="assets/img/icon-marubatsu-64.png" alt=""' in text, (
            f"{rel}: logo trong link da co aria-label phai alt rong")


def test_write_canvas_hidden_inside_labelled_button():
    study = (SRC / "content/study/index.html").read_text(encoding="utf-8")
    assert 'btn.setAttribute("aria-label", "Viết ký tự " + cell.ch)' in study
    assert 'cv.setAttribute("aria-hidden", "true")' in study


def test_ranking_trophy_emoji_hidden():
    ranking = (SRC / "content/ranking/index.html").read_text(encoding="utf-8")
    assert "🏆 League" not in ranking, "emoji cup chua an khoi AT"
    assert '<span aria-hidden="true">🏆</span> League' in ranking


def test_mascot_and_kanji_svg_text_alternatives_kept():
    chatbot = (ASSETS / "chatbot.js").read_text(encoding="utf-8")
    assert "img.alt = '';" in chatbot
    assert "img.setAttribute('aria-hidden', 'true');" in chatbot
    kanji = (ASSETS / "kanji-modal.js").read_text(encoding="utf-8")
    assert 'role="img" aria-label="Thứ tự nét ' in kanji
