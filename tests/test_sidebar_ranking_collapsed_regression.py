"""Regression: sidebar thu gon van vao duoc Xep hang.

Trinh tu loi 11/12/2026: thu gon sidebar thi muc con nhom Hoc bi
margin trai day icon ra ngoai, dac biet Xep hang khong vao duoc.
Ban tien hoa hien tai giu Xep hang trong #studyNavSub, co title +
aria-label khi nhan bi an, icon thut 14px kem vien cay dung o giua
muc cuoi, va trang /ranking bat mo nhom Hoc de thay muc dang chon.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIDEBAR = (ROOT / "frontend" / "src" / "partials" / "sidebar.html").read_text(
    encoding="utf-8"
)
LAYOUT = (ROOT / "frontend" / "assets" / "layout.js").read_text(encoding="utf-8")
GENERATED = (ROOT / "frontend" / "xep-hang.html").read_text(encoding="utf-8")


def test_ranking_link_keeps_name_when_sidebar_labels_hidden():
    for html in (SIDEBAR, GENERATED):
        assert 'href="/ranking"' in html
        assert 'data-nav="ranking" title="Xếp hạng" aria-label="Xếp hạng"' in html
    # Ranking la muc cuoi cua #studyNavSub, truoc Tra cuu cap chinh.
    sub = SIDEBAR.split('id="studyNavSub"', 1)[1].split(
        'data-nav="lookup"', 1
    )[0]
    assert sub.rfind('data-nav="ranking"') > sub.rfind('data-nav="kana"')


def test_collapsed_sidebar_ranking_icon_stays_inside_rail():
    # Rule chung bo margin trai truoc; rule rieng muc con sau do thut
    # icon 14px trong rail 72px, khong bi day ra ngoai nhu ban loi.
    general = LAYOUT.index(
        "'body.sidebar-collapsed #sidebar .side-nav-item "
        "{ margin-left: 0 !important; }'"
    )
    collapsed_tree = LAYOUT.split("Thu gon sidebar (Chu tich duyet them hinh", 1)[1]
    assert general < LAYOUT.index("Thu gon sidebar (Chu tich duyet them hinh")
    assert 'body.sidebar-collapsed #sidebar [data-nav="ranking"]' in collapsed_tree
    assert "position: relative; margin-left: 14px !important" in collapsed_tree
    assert (
        'body.sidebar-collapsed #sidebar [data-nav="ranking"]::before '
        "{ bottom: 50%; }"
    ) in collapsed_tree
    assert "body.sidebar-collapsed .side-label" in LAYOUT


def test_ranking_page_forces_study_group_open_and_hover_focus_reopen():
    assert "path === '/ranking'" in LAYOUT
    assert "if (onStudyPage) baseCollapsed = false;" in LAYOUT
    # Dong co dinh van mo tam thoi bang hover/focus de Tab/chuot toi
    # duoc Xep hang, roi tra ve trang thai co dinh khi roi nhom.
    assert "studyGroupEl.addEventListener('mouseenter'" in LAYOUT
    assert "studyGroupEl.addEventListener('focusin'" in LAYOUT
    assert "setStudyExpanded(true);" in LAYOUT
    assert "applyStudyCollapsed();" in LAYOUT
