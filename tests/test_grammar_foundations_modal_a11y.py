"""Ngữ pháp/Kiến thức nền: modal giữ focus + nút thẻ có tên riêng.

Modal đã có role=dialog, focus nút đóng, Escape và trả focus, nhưng Tab
vẫn thoát ra nền phía sau. Nút trên mọi thẻ ngữ pháp còn dùng cùng một
aria-label chung; nút mở/thu không nối tới vùng chi tiết bằng
aria-controls và nhãn vẫn nói "Mở rộng" sau khi đã mở.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRAMMAR = (ROOT / "frontend/src/content/grammar/index.html").read_text(encoding="utf-8")
FOUNDATIONS = (ROOT / "frontend/src/content/foundations/index.html").read_text(encoding="utf-8")


def test_grammar_card_buttons_name_the_point_and_control_detail():
    assert "aria-label=\"Xem chi tiết điểm ngữ pháp: ' + esc(p.title) + '\"" in GRAMMAR
    assert "aria-controls=\"' + detailId + '\"" in GRAMMAR
    assert "id=\"' + detailId + '\" class=\"grammar-detail" in GRAMMAR
    assert "data-title=\"' + esc(p.title) + '\"" in GRAMMAR
    assert "(expanded ? 'Thu gọn ' : 'Mở rộng ') + esc(p.title)" in GRAMMAR
    assert "btn.setAttribute('aria-label', (nowExpanded ? 'Thu gọn ' : 'Mở rộng ') + (btn.dataset.title || 'điểm ngữ pháp'))" in GRAMMAR


def test_grammar_modal_traps_tab_focus():
    assert "function trapGrammarModalTab(e)" in GRAMMAR
    assert "grammarModal.querySelectorAll('a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex=\"-1\"])')" in GRAMMAR
    assert "if (e.key === 'Tab' && grammarModal && !grammarModal.classList.contains('hidden')) trapGrammarModalTab(e);" in GRAMMAR
    assert "e.preventDefault();" in GRAMMAR
    assert "focusable[focusable.length - 1].focus();" in GRAMMAR
    assert "focusable[0].focus();" in GRAMMAR


def test_foundations_modal_traps_tab_focus():
    assert "function trapFoundationModalTab(e)" in FOUNDATIONS
    assert "modal.querySelectorAll('a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex=\"-1\"])')" in FOUNDATIONS
    assert "if (e.key === 'Tab' && !modal.classList.contains('hidden')) { trapFoundationModalTab(e); return; }" in FOUNDATIONS
    assert "e.preventDefault();" in FOUNDATIONS
    assert "focusable[focusable.length - 1].focus();" in FOUNDATIONS
    assert "focusable[0].focus();" in FOUNDATIONS
