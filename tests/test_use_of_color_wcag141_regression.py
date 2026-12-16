"""Regression dung mau WCAG 1.4.1 (ra 16/12/2026).

Ra DOM that 21 trang x sang/toi (du lieu gia/stub, SW block): 98 luot link
nam trong cau chu. Loi that: link ghi cong footer KanjiVG + CC BY-SA 3.0
cung mau/cung do dam voi chu xung quanh, khong gach chan khi nghi (chi
hover:underline) nen khong nhan ra la link neu khong re chuot; link trong
cau o auth/404 (Dang ky/Dang nhap/Mo trang Tra cuu) chi khac mau brand +
semibold, tuong phan voi chu xung quanh 1,8:1 sang / 1,03:1 toi, duoi
muc 3:1 can neu chi dua vao mau. Link chu dung rieng cung mau
(Quen mat khau/Ve trang dang nhap/Tham khao Admin) cung chi gach khi hover.
Sua: gach chan thuong truc cac link do. Link Altcha ben thu ba khong sua.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"


def _read(rel):
    return (SRC / rel).read_text(encoding="utf-8")


def _class_of(text, needle):
    m = re.search(r'<a\b[^>]*' + re.escape(needle) + r'[^>]*>', text)
    assert m, f"khong thay link {needle}"
    c = re.search(r'class="([^"]*)"', m.group(0))
    return c.group(1) if c else ""


def _assert_underlined(classes, where):
    tokens = classes.split()
    assert "underline" in tokens, (
        f"{where}: link trong cau phai gach chan thuong truc, "
        f"khong chi hover:underline (class={classes!r})")


def test_footer_credit_links_underlined():
    footer = _read("partials/footer.html")
    for needle in ("kanjivg.tagaini.net", "creativecommons.org"):
        _assert_underlined(_class_of(footer, needle), f"footer {needle}")


def test_auth_inline_links_underlined():
    cases = [("content/login/index.html", 'href="/register"'),
             ("content/register/index.html", 'href="/login"'),
             ("content/verify-email/index.html", 'href="/login"'),
             ("content/404/index.html", 'href="/lookup"')]
    for rel, needle in cases:
        _assert_underlined(_class_of(_read(rel), needle), f"{rel} {needle}")


def test_standalone_text_links_underlined():
    cases = [("content/login/index.html", 'href="/forgot-password"'),
             ("content/forgot-password/index.html", 'href="/login"')]
    for rel, needle in cases:
        _assert_underlined(_class_of(_read(rel), needle), f"{rel} {needle}")
    admin = _read("content/admin/index.html")
    m = re.search(r"<a href=.*?>Tham khảo</a>", admin)
    assert m, "khong thay link Tham khao Admin"
    c = re.search(r'class=\\"([^"\\]*)\\"', m.group(0)) or \
        re.search(r'class="([^"]*)"', m.group(0))
    _assert_underlined(c.group(1) if c else "", "admin Tham khao")


def test_no_hover_only_underline_inline_links_in_src():
    """Khong con link chu nao trong src chi gach chan khi hover, tru
    dieu huong footer (danh sach link rieng, nhan biet bang vi tri)."""
    offenders = []
    for path in SRC.rglob("*.html"):
        text = path.read_text(encoding="utf-8")
        for tag in re.findall(r"<a\b[^>]*>", text):
            if "hover:underline" not in tag:
                continue
            if "inline-flex" in tag:  # nav footer / nut link rieng
                continue
            offenders.append(f"{path.relative_to(SRC)}: {tag[:120]}")
    assert not offenders, (
        "link chi gach chan khi hover con sot:\n" + "\n".join(offenders))
