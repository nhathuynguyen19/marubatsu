"""Regression: modal Kanji dung chung mot ban + bam chu kanji o the hoc.

Chu tich 10:25-10:38 13/12/2026 + gach ::after 12:13 + bo chip
11:05: giu/bam the van lat nhu cu; moi chu kanji CO du lieu o mat
truoc la mot button rieng bam mo modal Kanji dung chung (the hoc +
trang Kanji mot ban, mot partial + mot module); chu khong du
lieu/kana giu chu thuong; mat lat khong chip nghia kanji.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = (ROOT / "frontend/src/content/study/index.html").read_text(encoding="utf-8")
KANJI = (ROOT / "frontend/src/content/kanji/index.html").read_text(encoding="utf-8")
PARTIAL = (ROOT / "frontend/src/partials/kanji-modal.html").read_text(encoding="utf-8")
MODULE = (ROOT / "frontend/assets/kanji-modal.js").read_text(encoding="utf-8")


def test_one_shared_modal_definition():
    assert PARTIAL.count('id="kanjiModal"') == 1
    for page in (STUDY, KANJI):
        assert '{% include "partials/kanji-modal.html" %}' in page
        assert 'src="assets/kanji-modal.js"' in page
        assert 'id="kanjiModal"' not in page
        assert 'id="kanjiModalBackdrop"' not in page
    assert "loadStrokeOrder" not in KANJI
    assert "MarubatsuKanjiModal.open" in KANJI
    assert "window.MarubatsuKanjiModal" in MODULE


def test_modal_content_and_z_index():
    for field in ("kanjiModalChar", "kanjiModalHanViet", "kanjiModalMeaning",
                  "kanjiModalOn", "kanjiModalKun", "kanjiModalMeta",
                  "kanjiModalContext", "kanjiModalSiblings",
                  "kanjiStrokeBox", "kanjiModalClose"):
        assert f'id="{field}"' in PARTIAL
    assert 'style="z-index:80;touch-action:none;overscroll-behavior:contain"' in PARTIAL
    assert 'role="dialog"' in PARTIAL and 'aria-modal="true"' in PARTIAL


def test_data_driven_clickable_chars_front_only():
    assert "KM.has(ch)" in STUDY
    assert 'b.className = "kanji-char-btn"' in STUDY
    assert "b.dataset.kanji = ch" in STUDY
    assert "ensureLoaded" in MODULE and "/catalog/kanji?limit=1000" in MODULE
    assert "/catalog/characters/" in MODULE
    # Mat truoc clickable, mat lat (reading) khong; khong chip mat lat.
    assert "setWordFormText(frontWrittenForm(w), true)" in STUDY
    assert "setWordFormText(reading, false)" in STUDY
    assert "kanjiChips" not in STUDY and "renderKanjiChips" not in STUDY
    assert "Trong từ " in STUDY
    assert "siblings: w ? kanjiCharsOf(w) : [ch]" in STUDY
    assert "Bấm chữ Hán để xem giải nghĩa" in STUDY


def test_click_kanji_does_not_flip_card():
    assert 'e.target.closest(".kanji-char-btn")) e.stopPropagation()' in STUDY
    assert "openKanjiFromCard(btn.dataset.kanji, btn)" in STUDY
    assert '".copy-btn, #listenBtn, .kanji-char-btn"' in STUDY
    assert "bindCardFlipGesture" in STUDY
    assert "bindKanjiButtons();" in STUDY and "loadKanjiDataset();" in STUDY
    # Vung cham >= 44px + gach cham ::after 3px (khong text-decoration).
    assert "min-width: max(44px, 1em); min-height: 44px" in STUDY
    assert "border-bottom: 3px dotted #D97706" in STUDY
    assert ".dark .kanji-char-btn::after" in STUDY
    assert ".kanji-char-btn:focus-visible" in STUDY


def test_module_close_focus_and_missing_fields():
    assert 'e.key === "Escape"' in MODULE
    assert "returnFocusTo" in MODULE
    assert 'value || "—"' in MODULE
    assert "closeBtn.focus()" in MODULE


def test_stroke_order_collapsed_by_default_lazy_expand():
    # Thu tu net thu gon mac dinh (modal gon tren mobile), chi tai/ve
    # khi bam Mo rong; nut du vung cham 44px + aria day du.
    assert 'id="kanjiStrokeToggle"' in PARTIAL
    assert 'aria-expanded="false"' in PARTIAL
    assert 'aria-controls="kanjiStrokePanel"' in PARTIAL
    assert 'style="min-height:44px"' in PARTIAL
    assert 'id="kanjiStrokePanel" class="hidden' in PARTIAL
    assert 'id="kanjiStrokeToggleLabel">Mở rộng<' in PARTIAL
    assert "Thứ tự nét viết" in PARTIAL
    # Mo modal/chuyen chu (fill -> resetStroke) va dong modal deu
    # thu gon lai; khong tu tai net khi chua mo rong.
    assert "resetStroke(item);" in MODULE
    assert MODULE.count("setStrokeExpanded(false)") >= 2
    assert 'label.textContent = strokeExpanded ? "Thu gọn" : "Mở rộng"' in MODULE
    assert 'toggle.setAttribute("aria-expanded"' in MODULE
    assert 'panel.classList.toggle("hidden", !strokeExpanded)' in MODULE


def test_stroke_expand_loads_once_and_hides_without_data():
    # Bam mo rong moi loadStrokes; cache theo chu, dang tai khong
    # tai trung, chi ve neu van dang xem dung chu do.
    assert "if (strokeExpanded) loadStrokes(currentItem);" in MODULE
    assert "strokeCache[ch]" in MODULE
    assert "if (strokeLoading[ch]) return;" in MODULE
    assert "if (current && current.char === ch) drawStrokes" in MODULE
    assert 'note.textContent = "Đang tải thứ tự nét…"' in MODULE
    assert '"Chưa có dữ liệu thứ tự nét."' in MODULE
    # Khong co thong tin net thi an ca hop, khong nut mo rong thua.
    assert "item.strokes > 0" in MODULE
    assert 'box.classList.toggle("hidden", !hasStrokeInfo)' in MODULE
