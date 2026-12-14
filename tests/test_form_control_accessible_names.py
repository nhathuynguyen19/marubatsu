"""Regression: o tim kiem/nhap lieu co ten truy cap, khong chi placeholder.

Ra a11y 15/12/2026: cac o tim kiem Tra cuu/Kanji/Ngu phap/Ghi chep/Admin,
3 o nhap Ghi chep, o sua inline Ghi chep, o ten hien thi/ten dang nhap
Profile va select vai tro Admin sinh dong chi dua placeholder (hoac khong
co nhan) nen trinh doc man hinh thieu ten truy cap on dinh, nhat la khi
o da co chu va placeholder bien mat. Khoa aria-label dung muc dich o ca
source lan generated.
"""

from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# (file source, id o nhap, aria-label ky vong)
STATIC_CONTROLS = [
    ("frontend/src/content/lookup/index.html", "pageSearch",
     "Tìm từ, cách đọc hoặc nghĩa"),
    ("frontend/src/content/kanji/index.html", "kanjiSearch",
     "Tìm kanji, cách đọc hoặc nghĩa"),
    ("frontend/src/content/grammar/index.html", "grammarSearch",
     "Tìm mẫu ngữ pháp, tiếng Nhật hoặc tiếng Việt"),
    ("frontend/src/content/add-words/index.html", "listSearch",
     "Tìm trong từ đã lưu"),
    ("frontend/src/content/add-words/index.html", "inWord", "Từ mới"),
    ("frontend/src/content/add-words/index.html", "inReading", "Cách đọc"),
    ("frontend/src/content/add-words/index.html", "inMeaning", "Nghĩa"),
    ("frontend/src/content/admin/index.html", "wordSearchInput",
     "Tìm từ, cách đọc hoặc nghĩa trong toàn bộ Kho"),
    ("frontend/src/content/admin/index.html", "searchInput",
     "Tìm người dùng theo email hoặc tên"),
    ("frontend/src/content/admin/index.html", "grammarSearchInput",
     "Tìm tiêu đề, mẫu câu hoặc cách dùng ngữ pháp"),
    ("frontend/src/content/profile/index.html", "newDisplayName",
     "Tên hiển thị mới"),
    ("frontend/src/content/profile/index.html", "newUsername",
     "Tên đăng nhập mới"),
]


def test_static_controls_have_aria_label():
    for rel, cid, label in STATIC_CONTROLS:
        src = _read(rel)
        m = re.search(r'<(?:input|select|textarea)\b[^>]*\bid="%s"[^>]*>' % cid, src)
        assert m, f"{rel}: khong thay o #{cid}"
        assert f'aria-label="{label}"' in m.group(0), (
            f"{rel} #{cid} thieu aria-label={label!r}: {m.group(0)[:160]}"
        )


def test_generated_controls_have_aria_label():
    # Ban generated phai mang cung aria-label (khong chi source).
    gen_map = {
        "lookup": "Tìm từ, cách đọc hoặc nghĩa",
        "kanji": "Tìm kanji, cách đọc hoặc nghĩa",
        "grammar": "Tìm mẫu ngữ pháp, tiếng Nhật hoặc tiếng Việt",
        "add-words": "Tìm trong từ đã lưu",
        "admin": "Tìm từ, cách đọc hoặc nghĩa trong toàn bộ Kho",
        "profile": "Tên hiển thị mới",
    }
    for page, label in gen_map.items():
        gen = _read(f"frontend/content-only/{page}.html")
        assert f'aria-label="{label}"' in gen, f"generated {page} thieu {label!r}"


def test_addwords_inline_edit_inputs_have_aria_label():
    src = _read("frontend/src/content/add-words/index.html")
    assert "['Từ', 'Cách đọc', 'Nghĩa']" in src
    assert "inp.setAttribute('aria-label'" in src


def test_admin_role_select_has_aria_label_with_user():
    src = _read("frontend/src/content/admin/index.html")
    assert 'aria-label="Vai trò của ' in src
    # Ten nguoi dung phai qua esc() de khong vo thuoc tinh.
    assert "esc(u.name || u.email || u.id)" in src
