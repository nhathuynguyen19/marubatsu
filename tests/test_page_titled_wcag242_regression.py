"""WCAG 2.4.2 Page Titled.

Moi trang phai co tieu de mo ta dung chu de/muc dich de nguoi dung
(ke ca trinh doc man hinh doc tieu de truoc noi dung) biet minh dang
o dau va phan biet cac tab. Marubatsu: 21 trang generated co title
duy nhat dang "Marubatsu ..." (tru file token xac minh Google),
tab-shell dat lai title theo view khi chuyen tab khong tai lai trang,
chatbot mo thi title thanh Chatbot va dong thi tra title cu, Manager
o /admin co title "Quan ly noi dung" khop h1 cua ho ke ca khi roi tab
Admin roi quay lai (shell khong duoc ghi de thanh "Quan tri").
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TITLE = re.compile(r"<title>([^<]*)</title>", re.I)


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")


def _generated_titles():
    titles = {}
    for p in sorted((ROOT / "frontend").glob("*.html")):
        if p.name.startswith("google") and p.name.endswith(".html"):
            continue  # token xac minh Search Console, khong phai trang
        m = TITLE.search(p.read_text(encoding="utf-8", errors="ignore"))
        titles[p.name] = m.group(1).strip() if m else ""
    return titles


def test_every_generated_page_has_descriptive_title():
    titles = _generated_titles()
    assert len(titles) >= 20, sorted(titles)
    for name, title in titles.items():
        assert title.startswith("Marubatsu"), (name, title)
        # Phan sau ten thuong hieu phai mo ta trang, khong de trong.
        rest = re.sub(r"^Marubatsu\s*[·—-]\s*", "", title)
        assert len(rest) >= 3, (name, title)


def test_generated_titles_are_unique():
    titles = _generated_titles()
    seen = {}
    dupes = []
    for name, title in titles.items():
        if title in seen:
            dupes.append((title, seen[title], name))
        seen[title] = name
    assert dupes == []


def test_tab_shell_titles_cover_every_view():
    shell = _read("frontend/assets/tab-shell.js")
    slugs = re.search(r"var SLUGS = \{(.*?)\};", shell, re.S)
    titles = re.search(r"var TITLES = \{(.*?)\};", shell, re.S)
    assert slugs and titles
    slug_paths = re.findall(r"'(/[^']*)'\s*:", slugs.group(1))
    title_paths = re.findall(r"'(/[^']*)'\s*:", titles.group(1))
    assert slug_paths, "khong doc duoc SLUGS"
    assert sorted(title_paths) == sorted(slug_paths)
    # Title shell phai khop title trang generated tuong ung.
    generated = set(_generated_titles().values())
    for title in re.findall(r":\s*'([^']+)'", titles.group(1)):
        assert title in generated, title


def test_chatbot_modal_title_round_trip():
    chatbot = _read("frontend/assets/chatbot.js")
    assert "document.title = 'Marubatsu · Chatbot'" in chatbot
    # Dong chatbot tra lai title truoc khi mo, khong de ket "Chatbot".
    assert "modalReturn = { title: document.title" in chatbot
    assert "document.title = ret.title" in chatbot


def test_manager_title_survives_tab_round_trip():
    # Manager gate doi h1 + title thanh "Quan ly noi dung"; khi roi
    # tab Admin roi quay lai, attach() goi setTitle('/admin') nen
    # shell phai giu title Manager theo h1 dang hien, khong ghi de
    # thanh "Quan tri" cua Admin.
    manager = _read("frontend/assets/manager-admin.js")
    assert "document.title = 'Marubatsu · Quản lý nội dung'" in manager
    shell = _read("frontend/assets/tab-shell.js")
    set_title = re.search(
        r"function setTitle\(path\) \{(.*?)\n  \}", shell, re.S)
    assert set_title, "khong tim thay setTitle"
    body = set_title.group(1)
    assert "Quản lý nội dung" in body, body
    assert "h1" in body, body
