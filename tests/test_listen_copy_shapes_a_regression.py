"""Regression Nghe tron brand / Copy vuong xam phuong an A (13/12).

Chu tich chon A: #listenBtn tron dac brand #2F4B7C icon trang,
#copyWordBtn vuong bo 7px giu lop xam. Cum Nghe/Copy mot hang
ngang moi co, mat 28px, vung cham 44px (ban tien hoa da live main
#410, port sang dev). Khoa hinh/mau sang-toi, hover, dang phat
xanh thang brand, DOM/vung cham/mat khong doi.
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


def test_listen_round_brand_light_dark_hover():
    for f, s in _texts():
        assert "#listenBtn .bubble-face { border-radius: 999px; background: #2F4B7C;" in s, f
        assert "border-color: #24405F; color: #FFFFFF; }" in s, f
        assert "#listenBtn:hover .bubble-face { background: #3A5C94;" in s, f
        assert ".dark #listenBtn .bubble-face { background: #2F4B7C;" in s, f
        assert "border-color: #5B7CA8; color: #FFFFFF; }" in s, f
        assert ".dark #listenBtn:hover .bubble-face { background: #3A5C94;" in s, f


def test_copy_square_7px_keeps_gray_layer():
    for f, s in _texts():
        assert "#copyWordBtn .bubble-face { border-radius: 7px; }" in s, f
        assert "#copyWordBtn:focus-visible { border-radius: 10px; }" in s, f
        assert "border: 1px solid #D1D5DB; background: #F9FAFB; color: #4B5563;" in s, f
        assert ".dark .card-bubble-btn .bubble-face { border-color: #3A3A3A; background: #262626; color: #D1D5DB; }" in s, f
        assert ".card-bubble-btn:hover .bubble-face { background: #EFF6FF; color: #1D4ED8; border-color: #93C5FD; }" in s, f


def test_playing_green_wins_over_brand():
    for f, s in _texts():
        brand = s.index("#listenBtn .bubble-face { border-radius: 999px;")
        playing = s.index("#listenBtn.is-playing .bubble-face { background: #16A34A;")
        dark_playing = s.index(".dark #listenBtn.is-playing .bubble-face { background: #22C55E;")
        assert brand < playing < dark_playing, f


def test_dom_touch_face_row_unchanged():
    for f, s in _texts():
        assert "#cardCornerActions { display: flex;" in s, f  # 15/12 hang trong suot tren chu
        assert "display: flex; flex-direction: row; flex-wrap: nowrap;" in s, f
        assert "align-items: center; gap: 2px; height: 44px;" in s, f
        assert "#cardCornerActions > * { flex: 0 0 auto; }" in s, f
        assert ".card-bubble-btn { width: 44px; height: 44px; flex: 0 0 44px;" in s, f
        assert ".card-bubble-btn .bubble-face { width: 28px; height: 28px;" in s, f
        assert "#cardCornerActions { flex-direction: column; }" not in s, f
        cluster = s.index('id="cardCornerActions"')
        listen = s.index('id="listenBtn"', cluster)
        copy_btn = s.index('id="copyWordBtn"', cluster)
        assert cluster < listen < copy_btn, f
