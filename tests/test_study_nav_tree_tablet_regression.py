"""Regression: thanh cay #studyNavSub lech o tablet 768-1023.

Trinh tu loi: mo trang co sidebar o 768x1024, nhom Hoc mo. Nam muc
cu duoc media query tablet keo vien doc/gach ngang sang -18px, rieng
Bang chu cai (kana, them vao nhom sau) bi sot khoi danh sach selector
nen giu -16px/12px cua desktop, lam duong doc gay khuc 2px.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIDEBAR = (ROOT / "frontend" / "src" / "partials" / "sidebar.html").read_text(
    encoding="utf-8"
)
LAYOUT = (ROOT / "frontend" / "assets" / "layout.js").read_text(encoding="utf-8")


def _study_sub_navs():
    sub = re.search(r'id="studyNavSub".*?</div>\s*</div>', SIDEBAR, re.S)
    assert sub is not None
    return re.findall(r'data-nav="([^"]+)"', sub.group(0))


def _tablet_block():
    start = LAYOUT.index("@media (min-width: 768px) and (max-width: 1023px)")
    end = LAYOUT.index("/* Thu gon sidebar", start)
    return LAYOUT[start:end]


def test_tablet_tree_offset_covers_every_study_subtab():
    navs = _study_sub_navs()
    assert navs == ["vocab", "grammar", "foundations", "kanji", "kana", "ranking"]
    block = _tablet_block()
    for pseudo, declarations in (
        ("::before", "left: -18px;"),
        ("::after", "left: -18px; width: 14px;"),
    ):
        generic = f"#studyNavSub > a{pseudo}" in block
        enumerated = all(f'[data-nav="{nav}"]{pseudo}' in block for nav in navs)
        assert generic or enumerated, pseudo
        assert declarations in block
