"""Ngữ pháp + Kiến thức nền: dropdown lọc listbox dùng bàn phím/mobile.

Exact-sequence khóa ở QA Playwright; test này khóa source + generated
để semantics/focus/vùng chạm không bị mất khi sửa sau này.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
GRAMMAR = (ROOT / "frontend/src/content/grammar/index.html").read_text(encoding="utf-8")
FOUND = (ROOT / "frontend/src/content/foundations/index.html").read_text(encoding="utf-8")


def test_grammar_dropdowns_have_listbox_semantics():
    for btn, menu in (("courseBtn", "courseMenu"), ("lessonBtn", "lessonMenu")):
        assert f'id="{btn}"' in GRAMMAR
        assert f'aria-controls="{menu}"' in GRAMMAR
        assert f'id="{menu}"' in GRAMMAR
    assert GRAMMAR.count('aria-haspopup="listbox"') >= 2
    assert GRAMMAR.count('role="listbox"') >= 2
    assert "function decorateGrammarDropdown" in GRAMMAR
    assert "option.setAttribute('role', 'option')" in GRAMMAR
    assert "option.setAttribute('aria-selected', String(selected))" in GRAMMAR
    assert "option.tabIndex = -1" in GRAMMAR


def test_foundations_group_dropdown_has_listbox_semantics():
    assert 'id="groupBtn"' in FOUND
    assert 'aria-haspopup="listbox"' in FOUND
    assert 'aria-controls="groupMenu"' in FOUND
    assert 'id="groupMenu"' in FOUND
    assert 'role="listbox"' in FOUND
    assert "function decorateGroupDropdown" in FOUND
    assert "option.setAttribute('role', 'option')" in FOUND
    assert "option.setAttribute('aria-selected', String(selected))" in FOUND
    assert "option.tabIndex = -1" in FOUND


def test_dropdown_keyboard_open_navigate_close_return_focus():
    for src, prefix in ((GRAMMAR, "Grammar"), (FOUND, "Group")):
        assert f"function open{prefix}Dropdown" in src
        assert f"function close{prefix}Dropdown" in src
        assert f"function on{prefix}DropdownButtonKeydown" in src
        assert f"function on{prefix}DropdownMenuKeydown" in src
        for key in ("ArrowDown", "ArrowUp", "Home", "End", "Tab", "Escape"):
            assert f"e.key === '{key}'" in src
        assert "btn.setAttribute('aria-expanded', 'true')" in src
        assert "btn.setAttribute('aria-expanded', 'false')" in src
        assert "if (returnFocus && btn) btn.focus()" in src
    gen = (ROOT / "frontend/ngu-phap.html").read_text(encoding="utf-8")
    assert "onGrammarDropdownMenuKeydown" in gen
    gen_content = (ROOT / "frontend/content-only/grammar.html").read_text(encoding="utf-8")
    assert "onGrammarDropdownMenuKeydown" in gen_content
    gen_f = (ROOT / "frontend/kien-thuc-nen.html").read_text(encoding="utf-8")
    assert "onGroupDropdownMenuKeydown" in gen_f
    gen_f_content = (ROOT / "frontend/content-only/foundations.html").read_text(encoding="utf-8")
    assert "onGroupDropdownMenuKeydown" in gen_f_content


def test_dropdown_touch_target_and_search_no_ios_zoom():
    # Nút mở + mục chọn Ngữ pháp cao tối thiểu 44px.
    assert ".course-opt, .lesson-opt { min-height: 44px" in GRAMMAR
    assert 'id="courseBtn" type="button" aria-haspopup="listbox" aria-expanded="false" aria-controls="courseMenu" class="h-11' in GRAMMAR
    assert 'id="lessonBtn" type="button" aria-haspopup="listbox" aria-expanded="false" aria-controls="lessonMenu" disabled class="h-11' in GRAMMAR
    # Ô tìm Ngữ pháp 16px mobile tránh iOS tự zoom, 14px từ sm.
    assert "text-base sm:text-sm" in GRAMMAR
    # Menu Khóa căn trái để không bị cắt mép trái trên mobile 390.
    assert 'id="courseMenu" role="listbox" aria-label="Chọn khóa" class="hidden absolute left-0' in GRAMMAR
    assert '@media (min-width: 640px) { #courseMenu { left: auto; right: 0; } }' in GRAMMAR
    # dataset.lesson là chuỗi, lessonId API là số: so sánh phải cùng kiểu.
    assert "String(p.lessonId) === String(currentLesson)" in GRAMMAR
    # Mục chọn Nhóm cao tối thiểu 44px; ô tìm 16px mobile, 15px từ sm.
    assert ".group-opt { min-height: 44px" in FOUND
    assert "text-base sm:text-[15px]" in FOUND
