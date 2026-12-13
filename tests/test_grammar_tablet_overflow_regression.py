"""Regression tran ngang 16px trang Ngu phap tablet 768 (13/12/2026).

Du lieu that A2-1 L7 co URL dai khong ngat duoc trong nghia
(https://www.marugoto-online.jp/a2/support/lesson/7_1/ dai 255px)
trong khi cot the o 768px chi rong 198px -> scrollWidth 784 > 768
ca sang/toi. The + modal phai co overflow-wrap:anywhere de ngat
token dai, khong cat noi dung.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/grammar/index.html",
    ROOT / "frontend/ngu-phap.html",
    ROOT / "frontend/content-only/grammar.html",
]


def test_grammar_card_wraps_long_tokens():
    for path in FILES:
        text = path.read_text(encoding="utf-8")
        assert ".grammar-card, #grammarModalBody { overflow-wrap: anywhere; }" in text, path


def test_grammar_two_column_layout_kept():
    # Khong "sua" tran bang cach bo 2 cot tablet hay an noi dung.
    for path in FILES:
        text = path.read_text(encoding="utf-8")
        assert "grammar-col flex flex-col gap-4 flex-1 min-w-0 w-full" in text, path
        assert "overflow-x: hidden" not in text, path
