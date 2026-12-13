"""Regression go #shelfHint thua (Chu tich 07:18 13/12/2026).

Dong goi y "Bam vao mot quyen sach..." duoi thanh tom tat chon nhieu bai
la thua (da co #multiSelectGuide). Khoa: khong con phan tu/CSS/JS
shelfHint o source + generated, ke sach/chon nhieu bai giu nguyen.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY_FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
    ROOT / "frontend/content-only/study.html",
]


def test_no_shelf_hint_anywhere_in_study():
    for path in STUDY_FILES:
        text = path.read_text(encoding="utf-8")
        assert "shelfHint" not in text, path
        assert "Bấm vào một quyển sách" not in text, path
        assert "Chạm sách để chọn/bỏ chọn" not in text, path


def test_bookshelf_and_multi_select_kept():
    for path in STUDY_FILES:
        text = path.read_text(encoding="utf-8")
        for marker in ('id="bookshelfCard"', 'id="bookGrid"',
                       'id="multiSelectGuide"', 'id="multiSelectBar"',
                       'id="multiSelectToggle"', 'id="multiSelectSummary"'):
            assert marker in text, (path, marker)


def test_no_dangling_hint_reference_in_render_bar():
    src = STUDY_FILES[0].read_text(encoding="utf-8")
    assert 'var toggle = $("multiSelectToggle");' in src
    assert "hint.textContent" not in src
