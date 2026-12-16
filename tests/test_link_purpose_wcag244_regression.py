"""Regression muc dich lien ket WCAG 2.4.4 (ra 16/12/2026).

Ra DOM that 22 trang x 390/1440 (du lieu gia/stub, SW block): khong link
thieu ten, khong href rong/#/javascript:, khong text mo ho tran. Loi that:
3 link target=_blank cua Marubatsu (footer KanjiVG + CC BY-SA 3.0, link
"Tham khao" tung diem ngu phap o Admin) chi rel=noopener (thieu
noreferrer), khong thong bao mo tab moi cho trinh doc man hinh, va ten
"Tham khao" lap lai cho nhieu dich khac nhau khong ro diem ngu phap nao.
Link Altcha ben thu ba khong thuoc source Marubatsu, khong sua o day.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend" / "src"
FRONTEND = ROOT / "frontend"


def _blank_links(text):
    return re.findall(r'<a\b[^>]*target="_blank"[^>]*>', text)


def test_footer_blank_links_rel_and_new_tab_notice():
    footer = (SRC / "partials/footer.html").read_text(encoding="utf-8")
    links = _blank_links(footer)
    assert len(links) == 2, f"footer phai co 2 link tab moi: {links}"
    for tag in links:
        assert 'rel="noopener noreferrer"' in tag, (
            f"link tab moi footer thieu rel=noopener noreferrer: {tag}")
        m = re.search(r'aria-label="([^"]+)"', tag)
        assert m and "mở trong tab mới" in m.group(1), (
            f"link tab moi footer khong thong bao mo tab moi: {tag}")
    names = [re.search(r'aria-label="([^"]+)"', t).group(1) for t in links]
    assert names[0].startswith("KanjiVG"), names
    assert names[1].startswith("CC BY-SA 3.0"), names


def test_admin_grammar_reference_link_purpose():
    admin = (SRC / "content/admin/index.html").read_text(encoding="utf-8")
    m = re.search(r"<a href=.*?>Tham khảo</a>", admin)
    assert m, "khong thay link Tham khao diem ngu phap o Admin"
    tag = m.group(0)
    assert 'rel="noopener noreferrer"' in tag, (
        f"link Tham khao thieu rel=noopener noreferrer: {tag}")
    assert "aria-label=" in tag and "g.title" in tag \
        and "mở trong tab mới" in tag, (
            f"ten link Tham khao phai ro diem ngu phap + tab moi: {tag}")


def test_no_blank_link_without_noreferrer_in_src():
    offenders = []
    for path in sorted(SRC.rglob("*.html")):
        for tag in _blank_links(path.read_text(encoding="utf-8")):
            if "noreferrer" not in tag:
                offenders.append(f"{path.relative_to(ROOT)}: {tag[:140]}")
    assert not offenders, "link tab moi thieu noreferrer:\n" + "\n".join(offenders)


def test_generated_footer_carries_fix():
    page = (FRONTEND / "index.html").read_text(encoding="utf-8")
    found = 0
    for tag in _blank_links(page):
        if "kanjivg" in tag or "creativecommons" in tag:
            found += 1
            assert 'rel="noopener noreferrer"' in tag, tag
            assert "mở trong tab mới" in tag, tag
    assert found == 2, f"generated index thieu link footer: {found}"
