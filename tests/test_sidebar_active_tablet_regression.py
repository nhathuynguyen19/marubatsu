"""Regression: muc sidebar cap tren dang active hien to o tablet.

Trinh tu loi: mo /lookup o 768x1024. Muc Tra cuu la
``#sidebar > nav > a.side-nav-item`` dang active (nen #DCE4F0), rong
215px trong sidebar 232px. Chu tich yeu cau an dung muc active cap
tren nay o man vua 768-1023; mobile sidebar da an san va desktop
>=1024 van phai hien muc active nhu cu.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LAYOUT = (ROOT / "frontend" / "assets" / "layout.js").read_text(encoding="utf-8")


def _tablet_block():
    start = LAYOUT.index("@media (min-width: 768px) and (max-width: 1023px)")
    end = LAYOUT.index("/* Thu gon sidebar", start)
    return LAYOUT[start:end]


def test_tablet_hides_only_top_level_active_sidebar_item():
    block = _tablet_block()
    selector = '#sidebar > nav > a.side-nav-item[aria-current="page"]'
    assert selector in block
    assert "display: none !important" in block
    # Khong an muc con nhom Hoc va khong an toan bo sidebar/nav.
    assert '#studyNavSub > a[aria-current="page"] { display: none' not in block
    assert "#sidebar > nav { display: none" not in block
