"""Regression #cardCornerActions flex mot hang + bubble 28px (13/12).

Trinh tu loi: mo Hoc mobile/tablet, Nghe va Copy xep doc do media
max-width 1023 ep flex-direction column. Sau sua: container row +
nowrap o moi co, con flex 0 0 auto (nut giu 44px, khong co meo),
khong rule column nao con lai trong source/generated.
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


def test_card_corner_actions_flex_row_nowrap_all_sizes():
    for f, s in _texts():
        assert "#cardCornerActions { position: absolute; top: 0; right: 0;" in s, f
        assert "display: flex; flex-direction: row; flex-wrap: nowrap;" in s, f
        assert "align-items: center; gap: 2px; max-width: 100%; }" in s, f
        assert "#cardCornerActions { flex-direction: column; }" not in s, f


def test_card_corner_actions_children_do_not_shrink():
    for f, s in _texts():
        assert "#cardCornerActions > * { flex: 0 0 auto; }" in s, f
        assert ".card-bubble-btn { width: 44px; height: 44px; flex: 0 0 44px;" in s, f
        cluster = s.index('id="cardCornerActions"')
        listen = s.index('id="listenBtn"', cluster)
        copy_btn = s.index('id="copyWordBtn"', cluster)
        panel = s.index('id="answerPanel"', cluster)
        assert cluster < listen < copy_btn < panel, f


def test_word_row_reserve_keeps_long_word_clear_of_cluster():
    for f, s in _texts():
        assert ".word-form-row { padding-left: 110px; padding-right: 110px;" in s, f
        assert ".word-form-row { padding-left: 96px; padding-right: 96px; }" in s, f
        assert ".word-form-row { padding-left: 48px;" not in s, f
        assert "#wordFace:has(> #cardCornerActions > .fb-ctx-btn) .word-form-row" in s, f
        assert "padding-left: 142px; padding-right: 142px;" in s, f
        assert "padding: 48px 16px 0;" in s, f
        assert "max-width: 100%; overflow-wrap: anywhere;" in s, f


def test_bubble_face_28px_icon_centered_hover_focus_kept():
    for f, s in _texts():
        assert ".card-bubble-btn .bubble-face { width: 28px; height: 28px;" in s, f
        assert ".card-bubble-btn .bubble-face { width: 36px" not in s, f
        # Vung bam van 44x44, icon 17 can giua trong bong 28.
        assert ".card-bubble-btn svg { width: 17px; height: 17px; }" in s, f
        assert "display: inline-flex; align-items: center; justify-content: center;" in s, f
        assert ".card-bubble-btn:hover .bubble-face" in s, f
        assert ".card-bubble-btn:focus-visible" in s, f
        assert ".dark .card-bubble-btn .bubble-face" in s, f
