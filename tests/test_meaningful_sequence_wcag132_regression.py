"""WCAG 1.3.2 Meaningful Sequence.

Hang Tra cuu: thi giac mobile la tu -> trang thai (goc phai tren) ->
nut hanh dong (hang duoi), desktop tu -> nut -> trang thai. Thu tu
DOM (trinh doc man hinh/Tab) phai doc tu -> trang thai -> hanh dong,
khong doc nut Nghe/Xem/Hoc truoc khi biet trang thai cua tu; thi giac
giu nguyen bang order class theo breakpoint.

Podium Xep hang: DOM 1-2-3 (doc dung thu hang) du thi giac >=640
xep 2-1-3 kieu buc trao giai; huy chuong co aria-label thu hang.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOOKUP = (ROOT / "frontend/src/content/lookup/index.html").read_text(encoding="utf-8")
RANKING = (ROOT / "frontend/src/content/ranking/index.html").read_text(encoding="utf-8")


def _row_html():
    start = LOOKUP.index("li.innerHTML =")
    end = LOOKUP.index("li.querySelector('[data-act=\"speak\"]')", start)
    return LOOKUP[start:end]


def test_lookup_row_dom_order_word_status_actions():
    row = _row_html()
    word = row.index('class="min-w-0 flex-1 order-1"')
    status = row.index('class="word-status')
    actions = row.index('data-act="speak"')
    assert word < status < actions


def test_lookup_row_visual_order_classes_kept():
    row = _row_html()
    # Mobile: tu 1, trang thai 2, hanh dong 3 (hang duoi, basis-full).
    # Desktop md: tu 1, hanh dong 2, trang thai 3.
    assert 'class="word-status order-2 md:order-3' in row
    assert 'class="order-3 md:order-2 basis-full md:basis-auto' in row


def test_podium_dom_order_is_rank_order_with_medal_label():
    assert "RANKING.slice(0, 3).forEach" in RANKING
    assert "card.className = 'rk-card rk-r' + pos" in RANKING
    assert 'aria-label="\' + MEDAL_LABEL[pos]' in RANKING
    # Thi giac buc trao giai >=640 giu nguyen.
    assert ".rk-r1 { grid-column: auto; order: 2; }" in RANKING
    assert ".rk-r2 { order: 1; }" in RANKING
    assert ".rk-r3 { order: 3; }" in RANKING
