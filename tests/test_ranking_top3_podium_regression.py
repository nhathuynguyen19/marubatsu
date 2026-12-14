"""Regression: Top 3 phuong an A buc vinh danh (Chu tich chon 13/12).

Loi cu: DOM render [hang 2, 1, 3], order chi bat tu sm: nen mobile
hien 2 -> 1 -> 3. Ban A: DOM 1-2-3, mobile hang 1 full-width tren
+ 2-3 cung hang, >=640px CSS order 2-1-3, buc vang/bac/dong.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _src() -> str:
    return (ROOT / "frontend/src/content/ranking/index.html").read_text(encoding="utf-8")


def test_dom_order_123_not_213():
    src = _src()
    assert "RANKING.slice(0, 3).forEach" in src
    assert "var order = [1, 0, 2]" not in src
    assert "card.dataset.rank = u.rank || pos" in src


def test_mobile_rank1_first_desktop_podium_213():
    src = _src()
    # mobile: 2 cot, hang 1 full-width hang tren (DOM dau tien)
    assert "#podium { display: grid; grid-template-columns: 1fr 1fr;" in src
    assert ".rk-r1 { grid-column: 1 / -1; }" in src
    # >=640px: 3 cot, order 2-1-3 chu dich
    assert "@media (min-width: 640px)" in src
    assert ".rk-r1 { grid-column: auto; order: 2; }" in src
    assert ".rk-r2 { order: 1; }" in src
    assert ".rk-r3 { order: 3; }" in src


def test_podium_a_structure_avatar_real():
    src = _src()
    # vuong mien + avatar lon vien vang hang 1, buc 3 bac
    assert "rk-crown" in src and "👑" in src
    assert ".rk-r1 .rk-av { width: 84px; height: 84px;" in src
    assert "border-color: #F59E0B" in src
    for cls, h in ((".rk-r1 .rk-ped", "118px"), (".rk-r2 .rk-ped", "86px"), (".rk-r3 .rk-ped", "66px")):
        assert cls in src and h in src
    # avatar that giu nguyen duong avatar_url + fallback chu cai
    assert "avatarHtml(u.name || u.username, idx, 'rk-av', u.avatar_url)" in src
    # so lieu trong buc + ten dai truncate
    assert "rk-st" in src and "từ thuộc · " in src
    assert "text-overflow: ellipsis" in src
