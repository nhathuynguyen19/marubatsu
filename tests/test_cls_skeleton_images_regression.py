"""Regression CLS Study/Ranking + anh/font (Marketing muc 18, 14/12/2026).

Khoa giu cho skeleton dung kich thuoc that, width/height moi anh tinh/dong,
fetchpriority anh hero trang chu va font-display: swap moi @font-face.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_study_bookshelf_rolled_back_no_skeleton_minheight():
    # Chu tich 10:10 14/12 rollback #bookshelfCard ve ban tot nhat B 5:7:
    # skeleton + min-height 344/352px + dropdown ep 74/92px cua CLS gay
    # khoang trong lon va cat nhan khoa, da go khoi ke sach (CLS Ranking
    # va anh/font ben duoi giu nguyen).
    s = read("frontend/src/content/study/index.html")
    assert "book-skeleton" not in s
    assert "#bookGrid { min-height:" not in s
    assert "#bookshelfCard .dropdown { width: 74px; }" not in s
    assert "#bookshelfCard .dropdown { width: 92px; }" not in s
    assert "aspect-ratio: 5 / 7;" in s


def test_ranking_skeleton_reserves_podium_banner_list_height():
    s = read("frontend/src/content/ranking/index.html")
    assert ".rk-note { height: 76px;" in s
    assert ".rk-banner { height: 155px;" in s
    assert ".rk-banner { height: 88px; }" in s
    assert ".rk-user { min-height: 40px;" in s
    assert "rk-zone-skeleton" in s
    assert "'.repeat(10)" in s
    assert "#myRank { min-height: 92px; }" in s
    assert "noteEl.textContent = periodNote()" in s
    assert "legendEl.innerHTML = legendHtml()" in s
    # Skeleton buc dung cau truc the that, khong con 3 khoi 64px chung.
    assert "rk-card rk-r' + pos" in s
    assert "'<div class=\"rk-skeleton\" aria-hidden=\"true\"></div>'.repeat(3)" not in s


def test_every_static_img_has_width_height():
    missing = []
    for path in SRC.rglob("*.html"):
        text = path.read_text(encoding="utf-8")
        for tag in re.findall(r"<img\b[^>]*>", text):
            if "width=" not in tag or "height=" not in tag:
                missing.append((str(path.relative_to(ROOT)), tag[:120]))
    assert missing == []


def test_dynamic_avatar_imgs_have_width_height():
    for path in [
        "frontend/src/content/ranking/index.html",
        "frontend/src/content/profile/index.html",
        "frontend/assets/auth.js",
    ]:
        text = read(path)
        for tag in re.findall(r"<img\b[^>]*>", text):
            assert "width=" in tag and "height=" in tag, (path, tag)
        # Anh tao bang createElement cung phai khai kich thuoc.
        for chunk in re.findall(r"createElement\('img'\)(.{0,220})", text, re.S):
            assert "img.width" in chunk and "img.height" in chunk, path


def test_home_hero_fetchpriority_and_intro_images_dimensions():
    home = read("frontend/src/content/home/index.html")
    # Hero khach A bo anh preview bi cat; linh vat khai kich thuoc chong CLS.
    assert 'chatbot-mascot-idle.gif" alt="" width="96" height="96"' in home
    assert "gioi-thieu-the-hoc.png" not in home
    intro = read("frontend/src/content/gioi-thieu/index.html")
    assert 'gioi-thieu-the-hoc-viet.png" width="1014" height="674"' in intro
    assert 'gioi-thieu-the-hoc.png" width="1014" height="450"' in intro
    assert 'gioi-thieu-ke-sach.png" width="1014" height="316"' in intro


def test_every_font_face_has_font_display_swap():
    css = read("frontend/assets/fonts.css")
    faces = css.count("@font-face")
    assert faces > 0
    assert css.count("font-display: swap;") == faces
    # Script sinh font ep swap ke ca khi CSS nguon thieu.
    assert "font-display: swap" in read("tools/subset-fonts.py")
