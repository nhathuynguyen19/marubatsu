"""Regression title Marubatsu len dau (Chu tich yeu cau 10:56 15/12/2026).

PWA khi them hien "Hoc -- Tu vung Marubatsu", tieu de trinh duyet cung
vay. Chuan hoa Marubatsu luon dung dau: "Marubatsu · <ten trang>",
trang chu giu "Marubatsu — Hoc tieng Nhat moi ngay", gioi thieu bo
trung lap. Khoa: title tinh moi trang src/content, TITLES tab-shell
khi chuyen tab, chatbot document.title, title SEO/og/twitter trong
app/seo.py, manifest name/short_name + apple title, va fallback
pageName cua layout khong tra ve "Marubatsu" sau khi lat title.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"

EXPECTED = {
    "home": "Marubatsu — Học tiếng Nhật mỗi ngày",
    "study": "Marubatsu · Học từ vựng",
    "grammar": "Marubatsu · Ngữ pháp",
    "foundations": "Marubatsu · Kiến thức nền",
    "kana": "Marubatsu · Bảng chữ cái",
    "kanji": "Marubatsu · Kanji",
    "lookup": "Marubatsu · Tra cứu",
    "add-words": "Marubatsu · Ghi chép từ vựng",
    "ranking": "Marubatsu · Xếp hạng",
    "chatbot": "Marubatsu · Chatbot",
    "admin": "Marubatsu · Quản trị",
    "profile": "Marubatsu · Hồ sơ",
    "login": "Marubatsu · Đăng nhập",
    "register": "Marubatsu · Đăng ký",
    "forgot-password": "Marubatsu · Quên mật khẩu",
    "reset-password": "Marubatsu · Đặt lại mật khẩu",
    "verify-email": "Marubatsu · Xác minh email",
    "privacy-policy": "Marubatsu · Chính sách bảo mật",
    "terms-of-use": "Marubatsu · Điều khoản sử dụng",
    "404": "Marubatsu · Không tìm thấy trang",
    "gioi-thieu": "Marubatsu — Bí kíp học Marugoto | Học từ vựng A1–A2 theo bài",
}

TAB_TITLES = {
    "/": "Marubatsu — Học tiếng Nhật mỗi ngày",
    "/study": "Marubatsu · Học từ vựng",
    "/grammar": "Marubatsu · Ngữ pháp",
    "/foundations": "Marubatsu · Kiến thức nền",
    "/kanji": "Marubatsu · Kanji",
    "/ranking": "Marubatsu · Xếp hạng",
    "/lookup": "Marubatsu · Tra cứu",
    "/add-words": "Marubatsu · Ghi chép từ vựng",
    "/kana": "Marubatsu · Bảng chữ cái",
    "/chatbot": "Marubatsu · Chatbot",
    "/admin": "Marubatsu · Quản trị",
    "/profile": "Marubatsu · Hồ sơ",
}


def _src_title(slug):
    text = (FRONTEND / "src" / "content" / slug / "index.html").read_text(
        encoding="utf-8")
    m = re.search(r"{% block title %}([^\n<]+){% endblock %}", text)
    assert m, slug
    return m.group(1).strip()


def test_static_page_titles_marubatsu_first():
    for slug, expected in EXPECTED.items():
        assert _src_title(slug) == expected, slug
    # Khong con trang nao chua khai bao title ngoai danh sach tren.
    slugs = {p.parent.name for p in
             (FRONTEND / "src" / "content").glob("*/index.html")}
    assert slugs == set(EXPECTED), slugs ^ set(EXPECTED)


def test_tab_shell_and_chatbot_dynamic_titles():
    shell = (FRONTEND / "assets" / "tab-shell.js").read_text(encoding="utf-8")
    for path, expected in TAB_TITLES.items():
        assert f"'{path}': '{expected}'" in shell, path
    chatbot = (FRONTEND / "assets" / "chatbot.js").read_text(encoding="utf-8")
    assert "document.title = 'Marubatsu · Chatbot';" in chatbot
    assert "document.title === 'Marubatsu · Chatbot'" in chatbot


def test_no_marubatsu_suffix_title_left():
    for base in (FRONTEND / "src", FRONTEND / "assets"):
        for p in base.rglob("*"):
            if p.suffix not in (".html", ".js") or not p.is_file():
                continue
            if re.search(r"\.[0-9a-f]{12}\.js$", p.name):
                continue  # ban hash generated, build lai se dong bo
            for line in p.read_text(
                    encoding="utf-8", errors="ignore").splitlines():
                if not any(k in line for k in
                           ("@@TITLE@@", "<title>", "document.title",
                            "': '", '": "')):
                    continue  # than trang/comment khong phai title
                assert "· Marubatsu" not in line, (p, line)
                assert "— Marubatsu" not in line, (p, line)


def test_manifest_and_apple_title_marubatsu_first():
    m = json.loads((FRONTEND / "manifest.webmanifest").read_text(
        encoding="utf-8"))
    assert m["name"].startswith("Marubatsu")
    assert m["short_name"] == "Marubatsu"
    for layout in ("layout.html", "layout-landing.html",
                   "layout-standalone.html"):
        text = (FRONTEND / "src" / layout).read_text(encoding="utf-8")
        assert ('<meta name="apple-mobile-web-app-title" '
                'content="Marubatsu">') in text, layout


def test_seo_og_titles_marubatsu_first():
    from app.seo import PUBLIC_PAGES
    for route, (title, _desc) in PUBLIC_PAGES.items():
        assert title.startswith("Marubatsu"), (route, title)
        assert title.count("Marubatsu") == 1, (route, title)


def test_layout_page_name_fallback_strips_brand_prefix():
    layout = (FRONTEND / "assets" / "layout.js").read_text(encoding="utf-8")
    # Sau khi lat title, split('·')[0] la "Marubatsu" — fallback phai
    # bo tien to thuong hieu de lay ten trang cho chip gop y.
    assert "split('·')[0]" not in layout
    assert "replace(/^Marubatsu\\s*[·—-]\\s*/, '')" in layout
