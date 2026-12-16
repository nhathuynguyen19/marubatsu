"""Images of Text WCAG 1.4.5 toan frontend.

Ra 16/12/2026: anh raster duy nhat chua chu la 3 anh chup giao dien
that o trang Gioi thieu (the hoc, luyen viet, ke sach) - trinh bay
thiet yeu de minh hoa man hinh that, moi anh co alt mo ta + figcaption
chu ke ben; va anh OG 1200x630 chi dung cho the chia se mang xa hoi,
kem og:image:alt + og:title/og:description bang chu that. Logo icon
va linh vat chatbot khong chua chu (alt rong). Bieu do duong cong quen
dung <text> SVG that (tuy chinh duoc), canvas chi ve so thu tu net
theo vi tri khong gian trong vung "Luyen viet". Khong anh nen chua
chu. Khoa chong troi: them anh raster moi ngoai danh muc da phan loai
thi test do de doi ra soat lai truoc khi dung.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Danh muc anh raster da ra va phan loai 16/12/2026.
ALLOWED_RASTER = {
    "apple-touch-icon.png",          # icon, khong chu
    "chatbot-mascot-idle-front.png",  # linh vat, khong chu
    "chatbot-mascot-idle.gif",
    "chatbot-mascot-working-front.png",
    "chatbot-mascot-working.gif",
    "gioi-thieu-ke-sach.png",         # anh chup giao dien that + alt/figcaption
    "gioi-thieu-the-hoc-viet.png",    # anh chup giao dien that + alt/figcaption
    "gioi-thieu-the-hoc.png",         # anh chup giao dien that + alt/figcaption
    "icon-marubatsu-128.png",         # logo, khong chu
    "icon-marubatsu-192.png",
    "icon-marubatsu-512.png",
    "icon-marubatsu-64.png",
    "icon-marubatsu-maskable-512.png",
    "og-gioi-thieu-1200x630.png",     # the chia se + alt/title/description chu
}


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")


def _sources():
    for base in ("frontend/src", "frontend/assets"):
        for p in (ROOT / base).rglob("*"):
            if p.suffix not in (".html", ".js", ".css"):
                continue
            if re.search(r"\.[a-f0-9]{8,}\.(js|css)$", p.name):
                continue
            if "altcha" in p.name:
                continue
            yield p


def test_raster_inventory_is_classified():
    actual = {p.name for p in (ROOT / "frontend/assets/img").iterdir()
              if p.is_file()}
    assert actual == ALLOWED_RASTER, (
        "Anh raster moi chua phan loai Images of Text: "
        f"{sorted(actual ^ ALLOWED_RASTER)}")


def test_ui_screenshots_have_alt_and_caption_text():
    s = _read("frontend/src/content/gioi-thieu/index.html")
    for name in ("gioi-thieu-the-hoc-viet.png", "gioi-thieu-the-hoc.png",
                 "gioi-thieu-ke-sach.png"):
        m = re.search(r'<img src="assets/img/' + re.escape(name) +
                      r'"[^>]*alt="([^"]+)"', s)
        assert m and len(m.group(1)) >= 40, name
    # Chu thich bang chu that ke ben moi anh chup
    assert s.count("<figcaption>") >= 3
    assert "Luyện viết từng chữ" in s and "Thẻ học rõ ràng" in s
    assert "Kệ sách trong Marubatsu" in s


def test_logo_and_mascot_images_have_no_text_alt_empty():
    for rel in ("frontend/src/partials/sidebar.html",
                "frontend/src/partials/header.html",
                "frontend/src/partials/footer.html",
                "frontend/src/partials/header-landing.html"):
        s = _read(rel)
        assert 'icon-marubatsu-64.png" alt=""' in s, rel
    home = _read("frontend/src/content/home/index.html")
    assert 'chatbot-mascot-idle.gif" alt=""' in home


def test_og_image_has_text_alternatives():
    s = _read("app/seo.py")
    assert "og-gioi-thieu-1200x630.png" in s
    assert 'property="og:image:alt"' in s
    assert 'property="og:title"' in s
    assert 'property="og:description"' in s
    assert 'name="twitter:image:alt"' in s


def test_no_text_baked_into_background_images():
    for p in _sources():
        text = p.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r"background(?:-image)?\s*:[^;]*url\(([^)]*)\)",
                             text):
            assert not re.search(r"\.(png|jpe?g|gif|webp|svg)", m.group(1)), \
                str(p.relative_to(ROOT))


def test_chart_labels_are_real_svg_text_and_canvas_only_stroke_numbers():
    lookup = _read("frontend/src/content/lookup/index.html")
    # Nhan bieu do la <text> SVG that, khong phai anh chu
    assert lookup.count("'<text ") >= 5
    assert 'id="miniCurveSvg" role="img" aria-label=' in lookup
    # Canvas chi ve so thu tu net (vi tri khong gian thiet yeu)
    hits = []
    for p in _sources():
        text = p.read_text(encoding="utf-8", errors="ignore")
        if "fillText" in text or "strokeText" in text:
            hits.append(str(p.relative_to(ROOT)))
    assert hits == ["frontend/src/content/study/index.html"], hits
    study = _read("frontend/src/content/study/index.html")
    assert "ctx.fillText(String(num), x, y);" in study
    assert 'id="writeCol" role="region" aria-label="Luyện viết"' in study
