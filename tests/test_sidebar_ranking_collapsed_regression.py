"""Regression: sidebar thu gon van vao duoc Xep hang.

Trinh tu loi 11/12/2026: thu gon sidebar thi muc con nhom Hoc bi
margin trai day icon ra ngoai, dac biet Xep hang khong vao duoc.
Chuan 15/12: Xep hang cap chinh ngoai #studyNavSub, co title +
aria-label, trang /ranking khong ep mo nhom Hoc.
Sua 15/12 02:42 (Chu tich bao kem anh): rail thu gon chi hien
icon cup can giua nhu moi muc, KHONG hien chu "Xep / hang" hai
dong; mo rong van icon + chu mot dong.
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
    sub = SIDEBAR.split('id="studyNavSub"', 1)[1].split('</div>', 1)[0]
    assert 'data-nav="ranking"' not in sub
    assert SIDEBAR.index('data-nav="ranking"') < SIDEBAR.index('data-nav="lookup"')


def test_collapsed_sidebar_ranking_icon_stays_inside_rail():
    # Rule chung bo margin trai truoc; rule rieng muc con sau do thut
    # icon 14px trong rail 72px, khong bi day ra ngoai nhu ban loi.
    general = LAYOUT.index(
        "'body.sidebar-collapsed #sidebar .side-nav-item "
        "{ margin-left: 0 !important; }'"
    )
    assert general < LAYOUT.index("Thu gon sidebar (Chu tich duyet them hinh")
    assert "body.sidebar-collapsed .side-label" in LAYOUT
    # Thu gon: nhan Xep hang an nhu moi muc (rule chung .side-label),
    # khong rule rieng hien chu nho duoi cup, khong xep cot icon+chu.
    assert ".mb-ranking-label { display: block" not in LAYOUT
    assert (
        'body.sidebar-collapsed #sidebar [data-nav="ranking"] '
        "{ flex-direction: column" not in LAYOUT
    )
    # Icon can giua theo rule chung cua moi muc khi thu gon.
    assert (
        "'body.sidebar-collapsed .side-nav-item "
        "{ justify-content: center;" in LAYOUT
    )
    # Mo rong: nhan van con trong DOM de hien icon + chu mot dong.
    assert '<span class="side-label mb-ranking-label">Xếp hạng</span>' in SIDEBAR


def test_ranking_page_does_not_force_study_group_open():
    on_study = LAYOUT.split("var onStudyPage =", 1)[1].split(";", 1)[0]
    assert "/ranking" not in on_study
    assert "if (onStudyPage) baseCollapsed = false;" in LAYOUT
    # Dong co dinh van mo tam thoi bang hover/focus de Tab/chuot toi
    # duoc cac muc Hoc, roi tra ve trang thai co dinh khi roi nhom.
    assert "studyGroupEl.addEventListener('mouseenter'" in LAYOUT
    assert "studyGroupEl.addEventListener('focusin'" in LAYOUT
    assert "setStudyExpanded(true);" in LAYOUT
    assert "applyStudyCollapsed();" in LAYOUT
