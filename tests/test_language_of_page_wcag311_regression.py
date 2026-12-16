"""WCAG 3.1.1 Language of Page.

Ngon ngu mac dinh cua moi trang phai khai bao bang thuoc tinh lang
tren phan tu <html> de trinh doc man hinh chon dung giong doc va
phat am. Marubatsu la giao dien tieng Viet: moi layout va moi trang
generated phai co <html lang="vi">; doan tieng Nhat ben trong dung
lang="ja" rieng (3.1.2, test_japanese_lang_regression). File xac
minh Google (google*.html) chi chua token, khong phai trang nguoi
dung nen mien tru. Khoa chong troi.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HASHED = re.compile(r"\.[0-9a-f]{10,}\.js$")
HTML_TAG = re.compile(r"<html\b[^>]*>", re.I)
LANG_ATTR = re.compile(r"""\blang\s*=\s*["']([^"']+)["']""", re.I)

LAYOUTS = [
    "frontend/src/layout.html",
    "frontend/src/layout-landing.html",
    "frontend/src/layout-standalone.html",
]


def _html_lang(text):
    m = HTML_TAG.search(text)
    assert m, "thieu the <html>"
    lm = LANG_ATTR.search(m.group(0))
    return lm.group(1) if lm else None


def test_every_layout_declares_vietnamese():
    for rel in LAYOUTS:
        text = (ROOT / rel).read_text(encoding="utf-8", errors="ignore")
        assert _html_lang(text) == "vi", rel


def test_every_generated_page_declares_vietnamese():
    pages = sorted((ROOT / "frontend").glob("*.html"))
    assert len(pages) >= 20, [p.name for p in pages]
    offenders = []
    for p in pages:
        if p.name.startswith("google") and p.name.endswith(".html"):
            continue  # token xac minh Search Console, khong phai trang
        text = p.read_text(encoding="utf-8", errors="ignore")
        if _html_lang(text) != "vi":
            offenders.append(p.name)
    assert offenders == []


def test_no_other_html_lang_in_sources():
    # Khong trang nguon nao khai bao lang khac vi tren <html>
    # (lang="ja" chi duoc o phan tu con, khong o goc trang).
    offenders = []
    for p in (ROOT / "frontend/src").rglob("*.html"):
        text = p.read_text(encoding="utf-8", errors="ignore")
        for m in HTML_TAG.finditer(text):
            lm = LANG_ATTR.search(m.group(0))
            if lm and lm.group(1) != "vi":
                offenders.append(str(p.relative_to(ROOT)))
    assert offenders == []


def test_js_never_rewrites_page_language():
    # Khong script nao doi lang cua <html> sau khi tai trang; neu sau
    # nay co chuyen ngon ngu giao dien thi phai cap nhat ca lang.
    pat = re.compile(
        r"documentElement\s*\.\s*lang\s*=|"
        r"documentElement\s*\.\s*setAttribute\(\s*['\"]lang['\"]|"
        r"documentElement\s*\[\s*['\"]lang['\"]\s*\]\s*=")
    offenders = []
    sources = list((ROOT / "frontend/src").rglob("*.html"))
    sources += [p for p in (ROOT / "frontend/assets").glob("*.js")
                if not HASHED.search(p.name) and ".min." not in p.name]
    for p in sources:
        if pat.search(p.read_text(encoding="utf-8", errors="ignore")):
            offenders.append(str(p.relative_to(ROOT)))
    assert offenders == []


def test_manifest_language_matches_page_language():
    manifest = json.loads(
        (ROOT / "frontend/manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest.get("lang") == "vi"
