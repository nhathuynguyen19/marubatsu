"""Regression: tablet 768 phai co so do cay noi muc con menu Hoc.

Trinh tu loi 12/12/2026: sidebar tablet da rong 232px va hien du
Tu vung/Ngu phap/Kien thuc nen/Kanji/Bang chu cai, nhung CSS vien doc +
gach ngang chi bat tu 1024px. Ket qua 768x1024 muc con khong thut vao,
khong co duong ke noi voi tab Hoc; desktop 1440 lai co.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAYOUT = (ROOT / "frontend" / "assets" / "layout.js").read_text(encoding="utf-8")
ITEMS = ("vocab", "grammar", "foundations", "kanji", "kana")


def test_tree_guide_starts_at_tablet_not_desktop():
    assert "'@media (min-width: 768px) {' +" in LAYOUT
    # Khong duoc quay lai gate desktop-only cho khoi cay mo rong.
    tree = LAYOUT.split("Vien doc subtab nhom Hoc", 1)[1].split(
        "Thu gon sidebar", 1
    )[0]
    assert "@media (min-width: 1024px)" not in tree
    assert "margin-left: 28px !important" in tree


def test_all_five_items_have_vertical_and_horizontal_connectors():
    tree = LAYOUT.split("Vien doc subtab nhom Hoc", 1)[1].split(
        "Thu gon sidebar", 1
    )[0]
    for nav in ITEMS:
        assert f'body:not(.sidebar-collapsed) #sidebar [data-nav="{nav}"]' in tree
        assert f'[data-nav="{nav}"]::before' in tree
        assert f'[data-nav="{nav}"]::after' in tree
    assert "border-left: 1px solid #E5E7EB" in tree
    assert "border-top: 1px solid #E5E7EB" in tree
    assert "border-color: #333333" in tree  # dark
    # Muc cuoi Bang chu cai dung ke doc o giua; Xep hang cap chinh ngoai cay.
    assert '[data-nav="kana"]::before { bottom: 50%; }' in tree
    assert '[data-nav="ranking"]' not in tree


def test_tablet_connector_offset_aligns_parent_icon():
    assert "@media (min-width: 768px) and (max-width: 1023px)" in LAYOUT
    tablet = LAYOUT.split(
        "@media (min-width: 768px) and (max-width: 1023px)", 1
    )[1].split("Thu gon sidebar", 1)[0]
    # Selector chung #studyNavSub > a phu ca kana, khong liet ke sot muc.
    assert "#studyNavSub > a::before" in tablet
    assert "#studyNavSub > a::after" in tablet
    assert "left: -18px; }" in tablet
    assert "left: -18px; width: 14px; }" in tablet
