"""Regression ke sach phuong an B (Chu tich chon 13/12/2026).

Trinh tu loi goc: sach #bookGrid > button chua co ty le co dinh —
mobile 5 cot co gian + padding doc (54.4x88 o 390, ty le doi theo
be rong may), >=768px co dinh 80x112; khong gay/mep trang/bookmark.
Mock B 5:7 duoc chon: aspect-ratio khoa cung moi co (mobile
56x78.4, tablet/desktop 64x89.6), gay 9px trai, mep trang 4px
phai, bo goc 3px trai/7px phai, bookmark ribbon ho phach goc tren
phai, chon vien ho phach, hover nhac 3px, focus vong cam 3px.
Tablet 768 sidebar chiem cho nen auto-fill 64px (giu kich thuoc
sach, so cot theo khung) tranh tran ngang.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
]


def _texts():
    return [(f, f.read_text(encoding="utf-8")) for f in FILES]


def test_book_fixed_ratio_5_7_all_sizes():
    for f, s in _texts():
        assert "aspect-ratio: 5 / 7;" in s, f
        assert "#bookGrid { grid-template-columns: repeat(5, 56px); gap: 12px;" in s, f
        assert "grid-template-columns: repeat(auto-fill, 64px);" in s, f
        assert "#bookGrid { grid-template-columns: repeat(8, 64px);" in s, f
        # kich thuoc cu khong con quyet hinh sach
        assert "md:w-20 md:h-28" not in s, f
        assert "repeat(8, 80px)" not in s, f
        assert 'id="bookGrid" class="grid"' in s, f


def test_book_shape_spine_pages_bookmark():
    for f, s in _texts():
        assert "border-radius: 3px 7px 7px 3px;" in s, f
        # gay sach 9px trai (::before) + mep trang 4px phai (::after)
        assert ".book::before" in s and "width: 9px;" in s, f
        assert ".book::after" in s and "width: 4px;" in s, f
        assert "repeating-linear-gradient(180deg, #FFF8E7 0 2px, #D9D2BE 2px 3px)" in s, f
        # bookmark ribbon ho phach goc tren phai, gan trong renderBookshelf
        assert ".book .book-ribbon" in s, f
        assert "right: 7px; top: 0; width: 11px; height: 30px;" in s, f
        assert 'el("span", "book-ribbon")' in s, f
        assert 'ribbon.setAttribute("aria-hidden", "true")' in s, f
        assert ".book-kd" in s and ".book-rk" in s, f


def test_book_states_selected_hover_focus():
    for f, s in _texts():
        assert ".book.active { box-shadow: 0 0 0 3px #F59E0B" in s, f
        assert ".book.active.selected" in s, f
        assert ".book:hover { filter: brightness(1.12); transform: translateY(-3px); }" in s, f
        assert ".book:focus-visible { outline: 3px solid #F59E0B; outline-offset: 3px; }" in s, f
        # chon nhieu van phan biet: vien xanh la + dau tick
        assert ".book.selected" in s and "book-check" in s, f
        assert "prefers-reduced-motion" in s, f
