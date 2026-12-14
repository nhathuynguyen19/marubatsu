"""Regression ke sach phuong an B (Chu tich chon 13/12/2026).

Trinh tu loi goc: sach #bookGrid > button chua co ty le co dinh —
mobile 5 cot co gian + padding doc (54.4x88 o 390, ty le doi theo
be rong may), >=768px co dinh 80x112; khong gay/mep trang/bookmark.
Mock B 5:7 duoc chon: aspect-ratio khoa cung moi co (sach toi da
56px mobile, 64px tu 768px), gay 9px trai, mep trang 4px phai,
bo goc 3px trai/7px phai, bookmark ribbon ho phach goc tren phai,
chon vien ho phach, hover nhac 3px, focus vong cam 3px.

Loi tiep theo (anh Chu tich 07:52 13/12): keo hep chua ve min-width
ma sach tran sang phai, grid khong tu xuong hang — mobile khoa
repeat(5, 56px) = 328px, khung 320/360 (tru padding con 262/302px)
thi cot 5 bi cat/tran; desktop khoa repeat(8, 64px) = 596px.
Sua: auto-fill minmax(min, max) + max-width tran cot (5 mobile /
8 tu 768px): so cot tu giam/xuong hang theo khung that, sach co
vua khung khi can, ty le 5:7 va kich thuoc toi da giu nguyen.
QA quet 320/360/390/480/600/768/1024/1440 sang/toi khoa khong
tran + xuong hang dung (qa-bookgrid-responsive-20261213.py).

Loi tiep theo (anh Chu tich 08:14 13/12, 753x667): tran max-width
328px mobile lam ke chi 5 cot don trai, thua khoang trong lon ben
phai; desktop tran 596px cung don trai o khung rong. Sua: bo moi
tran max-width/so cot, grid width 100% + auto-fill
minmax(min(56px,100%), 1fr) lap day khung o moi co, cot tu tang
theo khung that va gian deu 1fr, sach max-width 64px can giua
trong cot, ty le 5:7 giu nguyen. QA quet
320/390/480/600/753/768/1024/1440 sang/toi khoa khong tran,
khoang trong phai nho, 753 >= 9 cot (qa-bookgrid-fill-20261213.py).
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
    ROOT / "frontend/content-only/study.html",
]


def _texts():
    return [(f, f.read_text(encoding="utf-8")) for f in FILES]


def test_book_fixed_ratio_5_7_all_sizes():
    for f, s in _texts():
        assert "aspect-ratio: 5 / 7;" in s, f
        # kich thuoc cu khong con quyet hinh sach
        assert "md:w-20 md:h-28" not in s, f
        assert "repeat(8, 80px)" not in s, f
        assert 'id="bookGrid" class="grid"' in s, f


def test_bookgrid_responsive_no_fixed_columns():
    # Khoa so cot cung la goc loi tran 07:52; tran max-width la goc
    # loi don trai thua khoang trong phai 08:14: ca hai khong quay lai.
    for f, s in _texts():
        assert "repeat(5, 56px)" not in s, f
        assert "repeat(8, 64px)" not in s, f
        assert "max-width: 328px;" not in s, f
        assert "max-width: 596px;" not in s, f
        assert "justify-content: start;" not in s, f
        # Lap day khung moi co: cot tu tang theo khung that, gian 1fr.
        assert "#bookGrid { width: 100%;" in s, f
        assert ("grid-template-columns: repeat(auto-fill, "
                "minmax(min(56px, 100%), 1fr));") in s, f
        assert "gap: 12px; }" in s, f
        # Sach khong phinh qua 64px khi cot gian, can giua trong cot.
        assert ".book { position: relative; width: 100%; max-width: 64px;" in s, f
        assert "justify-self: center; aspect-ratio: 5 / 7;" in s, f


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


def test_book_check_does_not_overlap_bookmark():
    """Bookmark vang goc tren phai khong de dau tick xanh (13/12).

    Ribbon: right 7px, rong 11px -> nam o [rong_sach-18, rong_sach-7].
    Tick: left -7px, rong 22px -> nam o [-7, 15]. Sach hep nhat
    56px nen hai khoang cach nhau it nhat 56-18-15 = 23px.
    """
    for f, s in _texts():
        assert "right: 7px; top: 0; width: 11px; height: 30px;" in s, f
        assert ".book .book-check { position: absolute; top: -7px; left: -7px;" in s, f
        assert ".book .book-check { position: absolute; top: -7px; right: -7px;" not in s, f
        assert "z-index: 4; width: 22px; height: 22px;" in s, f
