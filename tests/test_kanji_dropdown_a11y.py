"""Kanji: dropdown Khoa/Bai/So net listbox dung ban phim/mobile.

Exact-sequence khoa o QA Playwright; test nay khoa source + generated
de semantics/focus/vung cham khong bi mat khi sua sau nay.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
KANJI = (ROOT / "frontend/src/content/kanji/index.html").read_text(encoding="utf-8")


def test_kanji_dropdowns_have_listbox_semantics():
    for btn, menu in (
        ("courseBtn", "courseMenu"),
        ("lessonBtn", "lessonMenu"),
        ("strokeBtn", "strokeMenu"),
    ):
        assert f'id="{btn}"' in KANJI
        assert f'aria-controls="{menu}"' in KANJI
        assert f'id="{menu}"' in KANJI
    assert KANJI.count('aria-haspopup="listbox"') >= 3
    assert KANJI.count('role="listbox"') >= 3
    assert "function decorateKanjiDropdown" in KANJI
    assert "option.setAttribute('role', 'option')" in KANJI
    assert "option.setAttribute('aria-selected', String(selected))" in KANJI
    assert "option.tabIndex = -1" in KANJI


def test_kanji_dropdown_keyboard_open_navigate_close_return_focus():
    assert "function openKanjiDropdown" in KANJI
    assert "function closeKanjiDropdown" in KANJI
    assert "function onKanjiDropdownButtonKeydown" in KANJI
    assert "function onKanjiDropdownMenuKeydown" in KANJI
    for key in ("ArrowDown", "ArrowUp", "Home", "End", "Tab", "Escape"):
        assert f"e.key === '{key}'" in KANJI
    assert "btn.setAttribute('aria-expanded', 'true')" in KANJI
    assert "btn.setAttribute('aria-expanded', 'false')" in KANJI
    assert "if (returnFocus && btn) btn.focus()" in KANJI
    gen = ROOT / "frontend/kanji.html"
    assert "onKanjiDropdownMenuKeydown" in gen.read_text(encoding="utf-8")
    gen_content = ROOT / "frontend/content-only/kanji.html"
    assert "onKanjiDropdownMenuKeydown" in gen_content.read_text(encoding="utf-8")


def test_kanji_dropdown_options_touch_target_and_search_no_ios_zoom():
    # Muc chon sinh dong + tinh deu cao toi thieu 44px.
    assert ".course-opt, .lesson-opt, .stroke-opt { min-height: 44px" in KANJI
    # O tim 16px mobile tranh iOS tu zoom, 15px tu sm tro len.
    assert "text-base sm:text-[15px]" in KANJI
    # Menu Khoa can trai de khong bi cat me trai tren mobile 390.
    assert "menu_id_attr='id=\"courseMenu\" role=\"listbox\" aria-label=\"Chọn khóa\"', menu_class='hidden absolute left-0" in KANJI
