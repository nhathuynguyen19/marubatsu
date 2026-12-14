"""Regression: rollback bang mau 1 #672 (Chu tich dinh chinh 21:33 14/12).

Mau cu nhin ro hon: thanh tien do do/vang/xanh bao hoa, so lieu toi
tuong ung, so lieu sang giu dam. Khoa ca source Study va generated
de palette-1 pastel khong quay lai khi rebuild/deploy.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
    ROOT / "frontend/content-only/study.html",
]

OLD_RULES = [
    ".bar-due { background-color: #C93A1D; }",
    ".bar-half { background-color: #EAB308; }",
    ".bar-known { background-color: #16A34A; }",
    ".dark .stat-known-num { color: #4ADE80; }",
    ".dark .stat-half-num { color: #FBBF24; }",
    ".dark .stat-due-num { color: #F87171; }",
    ".dark .stat-total-num { color: #D1D5DB; }",
]

PALETTE1_RULES = [
    ".bar-due { background-color: #E58A8A; }",
    ".bar-half { background-color: #E7C46A; }",
    ".bar-known { background-color: #7DD3A7; }",
    ".dark .stat-known-num { color: #7DD3A7; }",
    ".dark .stat-half-num { color: #E7C46A; }",
    ".dark .stat-due-num { color: #E58A8A; }",
    ".dark .stat-total-num { color: #E5E7EB; }",
]

LIGHT_NUMBERS_KEPT = [
    ".stat-known-num { color: #15803D; }",
    ".stat-half-num { color: #B45309; }",
    ".stat-due-num { color: #C93A1D; }",
    ".stat-total-num { color: #374151; }",
]


def test_progress_bars_and_dark_numbers_use_old_colors():
    for f in FILES:
        s = f.read_text(encoding="utf-8")
        for rule in OLD_RULES:
            assert rule in s, (f, rule)
        for rule in PALETTE1_RULES:
            assert rule not in s, (f, rule)


def test_light_numbers_stay_dark_for_contrast():
    for f in FILES:
        s = f.read_text(encoding="utf-8")
        for rule in LIGHT_NUMBERS_KEPT:
            assert rule in s, (f, rule)
