"""Regression: bang mau 1 cho thanh/so tien do Hoc (Chu tich duyet 14/12).

Port nguyen 7 rule cua feat-palette-1 (3d36797): thanh tien do pastel
hong/vang/mint, so lieu toi cung tong; so lieu sang giu nguyen dam.
Khoa ca source Study va generated de khong lech khi rebuild.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
    ROOT / "frontend/content-only/study.html",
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

OLD_RULES = [
    ".bar-due { background-color: #C93A1D; }",
    ".bar-half { background-color: #EAB308; }",
    ".bar-known { background-color: #16A34A; }",
    ".dark .stat-known-num { color: #4ADE80; }",
    ".dark .stat-half-num { color: #FBBF24; }",
    ".dark .stat-due-num { color: #F87171; }",
    ".dark .stat-total-num { color: #D1D5DB; }",
]

LIGHT_NUMBERS_KEPT = [
    ".stat-known-num { color: #15803D; }",
    ".stat-half-num { color: #B45309; }",
    ".stat-due-num { color: #C93A1D; }",
    ".stat-total-num { color: #374151; }",
]


def test_progress_bars_and_dark_numbers_use_palette1():
    for f in FILES:
        s = f.read_text(encoding="utf-8")
        for rule in PALETTE1_RULES:
            assert rule in s, (f, rule)
        for rule in OLD_RULES:
            assert rule not in s, (f, rule)


def test_light_numbers_stay_dark_for_contrast():
    for f in FILES:
        s = f.read_text(encoding="utf-8")
        for rule in LIGHT_NUMBERS_KEPT:
            assert rule in s, (f, rule)
