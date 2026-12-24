"""WCAG 1.3.2 Meaningful Sequence.

Hang Tra cuu: thi giac moi kich thuoc la tu -> trang thai -> nut
hanh dong ngoai cung ben phai (Chu tich 24/12/2026 doi cho div trang
thai truoc cum nut de cum nut thang hang doc bat ke do dai chu trang
thai; mobile cum nut hang duoi can phai). Thu tu DOM (trinh doc man
hinh/Tab) doc tu -> trang thai -> hanh dong, khop thi giac.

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
    # Moi kich thuoc: tu 1, trang thai 2, hanh dong 3 ngoai cung phai.
    # Mobile cum nut xuong hang duoi (basis-full) va can phai.
    assert 'class="word-status order-2 shrink-0' in row
    assert 'class="word-actions order-3 basis-full md:basis-auto shrink-0 flex items-center justify-end' in row
    assert "md:order-3" not in row and "md:order-2" not in row


def test_podium_dom_order_is_rank_order_with_medal_label():
    assert "RANKING.slice(0, 3).forEach" in RANKING
    assert "card.className = 'rk-card rk-r' + pos" in RANKING
    assert 'aria-label="\' + MEDAL_LABEL[pos]' in RANKING
    # Thi giac buc trao giai >=640 giu nguyen.
    assert ".rk-r1 { grid-column: auto; order: 2; }" in RANKING
    assert ".rk-r2 { order: 1; }" in RANKING
    assert ".rk-r3 { order: 3; }" in RANKING
