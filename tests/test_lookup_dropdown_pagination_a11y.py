"""Tra cuu: dropdown listbox + phan trang dung ban phim/mobile.

Exact-sequence khoa o QA Playwright; test nay khoa source + generated
de semantics/focus/vung cham khong bi mat khi sua sau nay.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
LOOKUP = (ROOT / "frontend/src/content/lookup/index.html").read_text(encoding="utf-8")


def test_lookup_dropdowns_have_listbox_semantics():
    for btn, menu in (
        ("filterBtn", "filterMenu"),
        ("courseBtn", "courseMenu"),
        ("lessonBtn", "lessonMenu"),
        ("perPageBtn", "perPageMenu"),
    ):
        assert f'id="{btn}"' in LOOKUP
        assert f'aria-controls="{menu}"' in LOOKUP
        assert f'id="{menu}"' in LOOKUP
    assert LOOKUP.count('aria-haspopup="listbox"') >= 4
    assert LOOKUP.count('role="listbox"') >= 4
    assert LOOKUP.count('role="option"') >= 8
    assert "function decorateLookupDropdown" in LOOKUP
    assert "option.setAttribute('role', 'option')" in LOOKUP
    assert "option.setAttribute('aria-selected', String(selected))" in LOOKUP
    assert "option.tabIndex = -1" in LOOKUP


def test_lookup_dropdown_keyboard_open_navigate_close_return_focus():
    assert "function openLookupDropdown" in LOOKUP
    assert "function closeLookupDropdown" in LOOKUP
    assert "function onLookupDropdownButtonKeydown" in LOOKUP
    assert "function onLookupDropdownMenuKeydown" in LOOKUP
    for key in ("ArrowDown", "ArrowUp", "Home", "End", "Tab"):
        assert f"e.key === '{key}'" in LOOKUP
    assert "btn.setAttribute('aria-expanded', 'true')" in LOOKUP
    assert "btn.setAttribute('aria-expanded', 'false')" in LOOKUP
    assert "if (returnFocus && btn) btn.focus()" in LOOKUP
    # Chon muc dong menu, dong bo expanded va tra focus ve nut mo.
    assert "closeLookupDropdown(filterBtn, filterMenu, true)" in LOOKUP
    assert "closeLookupDropdown(courseBtn, courseMenu, true)" in LOOKUP
    assert "closeLookupDropdown(lessonBtn, lessonMenu, true)" in LOOKUP
    assert "closeLookupDropdown(perPageBtn, perPageMenu, true)" in LOOKUP
    gen = ROOT / "frontend/tra-cuu.html"
    assert "onLookupDropdownMenuKeydown" in gen.read_text(encoding="utf-8")
    gen_content = ROOT / "frontend/content-only/lookup.html"
    assert "onLookupDropdownMenuKeydown" in gen_content.read_text(encoding="utf-8")


def test_lookup_pagination_and_row_actions_mobile_a11y():
    assert ".row-act { width: 44px; height: 44px" in LOOKUP
    assert ".page-btn { min-width: 44px; height: 44px" in LOOKUP
    assert ".page-ellipsis { min-width: 44px; height: 44px" in LOOKUP
    assert "b.setAttribute('aria-current', 'page')" in LOOKUP
    assert "s.setAttribute('aria-hidden', 'true')" in LOOKUP
    # Nut lap lai moi dong phai kem tu de trinh doc man hinh phan biet.
    assert "'Nghe từ ' + w.word" in LOOKUP
    assert "'Xem chi tiết từ ' + w.word" in LOOKUP
    assert "'Học từ ' + w.word" in LOOKUP
    # O tim 16px mobile tranh iOS tu zoom; ket qua duoc thong bao lich su.
    assert 'class="w-full h-12 pl-11 pr-4' in LOOKUP
    assert "text-base md:text-[15px]" in LOOKUP
    assert "subtitle.setAttribute('role', 'status')" in LOOKUP
    assert "subtitle.setAttribute('aria-live', 'polite')" in LOOKUP
