"""Regression Ghi chep tu vung (An): tuong phan placeholder + doi ten.

Chu tich bao 11/12: placeholder "Viet tu moi vao day.../cach doc/nghia"
#9CA3AF qua nhat tren to giay trang (ca dark) -> #4B5563 nghieng, chu da
nhap den thang. Cung dot doi ten "Bo sung tu vung" -> "Ghi chep tu vung"
giu URL /add-words: tieu de trang/tab, sidebar, bottomnav, the trang chu.
PR #145/#227 da merge dev; test nay khoa khong hoi quy ve ten/mau cu.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADD_WORDS = [
    ROOT / "frontend/src/content/add-words/index.html",
    ROOT / "frontend/bo-sung-tu-vung.html",
    ROOT / "frontend/content-only/add-words.html",
]


def test_placeholder_contrast_italic_on_paper():
    for path in ADD_WORDS:
        text = path.read_text(encoding="utf-8")
        assert ".paper-lines input::placeholder { color: #4B5563; opacity: 1; font-style: italic; }" in text, path
        assert "input::placeholder { color: #9CA3AF" not in text, path
        for ph in ('placeholder="Viết từ mới vào đây..."', 'placeholder="cách đọc"', 'placeholder="nghĩa"'):
            assert ph in text, (path, ph)


def test_rename_ghi_chep_everywhere_user_facing():
    src = ADD_WORDS[0].read_text(encoding="utf-8")
    assert "Marubatsu · Ghi chép từ vựng" in src
    assert "page_header(title='Ghi chép từ vựng'" in src
    sidebar = (ROOT / "frontend/src/partials/sidebar.html").read_text(encoding="utf-8")
    assert '<span class="side-label">Ghi chép từ vựng</span>' in sidebar
    bottomnav = (ROOT / "frontend/src/partials/bottomnav.html").read_text(encoding="utf-8")
    assert ">Ghi chép</span>" in bottomnav
    home = (ROOT / "frontend/src/content/home/index.html").read_text(encoding="utf-8")
    assert "Ghi chép từ vựng" in home
    tab_shell = (ROOT / "frontend/assets/tab-shell.js").read_text(encoding="utf-8")
    assert "'/add-words': 'Marubatsu · Ghi chép từ vựng'" in tab_shell
    for path in ADD_WORDS[1:]:
        assert "Ghi chép từ vựng" in path.read_text(encoding="utf-8"), path


def test_no_old_name_user_facing():
    targets = ADD_WORDS + [
        ROOT / "frontend/src/partials/sidebar.html",
        ROOT / "frontend/src/partials/bottomnav.html",
        ROOT / "frontend/src/content/home/index.html",
        ROOT / "frontend/assets/tab-shell.js",
        ROOT / "tools/test-layout.py",
    ]
    for path in targets:
        assert "Bổ sung từ vựng" not in path.read_text(encoding="utf-8"), path
