"""Regression: modal Kanji dung chung mot ban + bam chu kanji o the hoc.

Chu tich 10:25-10:38 13/12/2026: giu/bam the van lat nhu cu; moi chu
kanji CO du lieu la mot div/button rieng bam mo modal Kanji dung
chung (the hoc + trang Kanji mot ban); chu khong du lieu khong co
div kanji, khong bam duoc; du lieu bo sung sau tu co div.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = (ROOT / "frontend/src/content/study/index.html").read_text(encoding="utf-8")
KANJI = (ROOT / "frontend/src/content/kanji/index.html").read_text(encoding="utf-8")
PARTIAL = (ROOT / "frontend/src/partials/kanji-modal.html").read_text(encoding="utf-8")
MODULE = (ROOT / "frontend/assets/kanji-modal.js").read_text(encoding="utf-8")


def test_one_shared_modal_definition():
    # Mot partial markup duy nhat, ca hai trang cung include + nap module.
    assert PARTIAL.count('id="kanjiModal"') == 1
    for page in (STUDY, KANJI):
        assert "@include:partials/kanji-modal.html" in page
        assert 'src="assets/kanji-modal.js"' in page
        # Khong con markup modal inline o tung trang.
        assert 'id="kanjiModal"' not in page
        assert 'id="kanjiModalBackdrop"' not in page
    # Trang Kanji khong con logic modal/net inline, chi goi module.
    assert "loadStrokeOrder" not in KANJI
    assert "MarubatsuKanjiModal.open" in KANJI
    assert "window.MarubatsuKanjiModal" in MODULE


def test_modal_content_and_z_index():
    for field in ("kanjiModalChar", "kanjiModalHanViet", "kanjiModalMeaning",
                  "kanjiModalOn", "kanjiModalKun", "kanjiModalMeta",
                  "kanjiModalContext", "kanjiModalSiblings",
                  "kanjiStrokeBox", "kanjiStrokeToggle",
                  "kanjiStrokeToggleLabel", "kanjiStrokePanel",
                  "kanjiStrokeSvg", "kanjiStrokeNote",
                  "kanjiModalClose"):
        assert f'id="{field}"' in PARTIAL
    # Tren the/header/bottomnav, duoi feedback 90/tour 95, inline de
    # khong phu thuoc class Tailwind chua build.
    assert 'style="z-index:80"' in PARTIAL
    assert 'role="dialog"' in PARTIAL and 'aria-modal="true"' in PARTIAL


def test_data_driven_clickable_chars():
    # Xac dinh kanji bang du lieu: chi chu co trong dataset moi thanh
    # button; chu khong du lieu/kana giu text thuong.
    assert "KM.has(ch)" in STUDY
    assert 'b.className = "kanji-char-btn"' in STUDY
    assert 'b.dataset.kanji = ch' in STUDY
    assert "ensureLoaded" in MODULE and "/catalog/kanji?limit=1000" in MODULE
    assert "/catalog/characters/" in MODULE  # net viet
    # Mat lat KHONG con chip nghia kanji (loai bo truc tiep 11:05 13/12);
    # chi bam chu o mat truoc mo modal.
    assert 'id="kanjiChips"' not in STUDY
    assert "kanji-chip" not in STUDY
    assert "renderKanjiChips" not in STUDY
    # Ngu canh + siblings chuyen chu trong tu.
    assert "Trong từ " in STUDY
    assert "siblings: w ? kanjiCharsOf(w) : [ch]" in STUDY


def test_click_kanji_does_not_flip_card():
    # pointerdown tren chu bi chan truoc cu chi lat; click mo
    # modal + stopPropagation; ban phim Enter/Space tren chu khong
    # bi handler lat the nuot.
    assert 'e.target.closest(".kanji-char-btn")) e.stopPropagation()' in STUDY
    assert "openKanjiFromCard(btn.dataset.kanji, btn)" in STUDY
    assert '".copy-btn, #listenBtn, #viewFormsBtn, .kanji-char-btn"' in STUDY
    # Giu/bam ngoai chu van lat: handler cu chi bo qua BUTTON.
    assert "bindCardFlipGesture" in STUDY
    # Vung cham >= 44px + gach cham ho phach ve bang ::after
    # (text-decoration tren inline-flex khong ve o iOS, 12:13 13/12).
    assert "min-width: max(44px, 1em); min-height: 44px" in STUDY
    assert ".kanji-char-btn::after" in STUDY
    assert "border-bottom: 3px dotted #D97706" in STUDY


def test_module_close_focus_and_missing_fields():
    assert 'e.key === "Escape"' in MODULE
    assert "returnFocusTo" in MODULE
    assert 'value || "—"' in MODULE  # thieu truong hien —, khong bia
    assert "closeBtn.focus()" in MODULE


def test_stroke_order_collapsed_by_default():
    # Chu tich 11:00 13/12: tu dai lam modal dai -> thu tu net la
    # nut mo rong, thu gon mac dinh, bam moi hien.
    assert 'id="kanjiStrokeToggle" type="button"' in PARTIAL
    assert 'aria-expanded="false"' in PARTIAL
    assert 'aria-controls="kanjiStrokePanel"' in PARTIAL
    assert 'id="kanjiStrokePanel" class="hidden pt-3"' in PARTIAL
    assert 'id="kanjiStrokeToggleLabel">Mở rộng</span>' in PARTIAL
    assert 'style="min-height:44px"' in PARTIAL
    # Moi lan fill (mo modal/chuyen sibling) reset thu gon; dong modal
    # cung reset. Chi tai/ve net sau khi bam mo rong.
    assert "var strokeExpanded = false;" in MODULE
    assert "function resetStroke(item)" in MODULE
    assert "setStrokeExpanded(false);" in MODULE
    assert "resetStroke(item);" in MODULE
    assert "renderSiblings();\n    loadStrokes(item);" not in MODULE
    assert "if (strokeExpanded) loadStrokes(currentItem);" in MODULE
    assert 'label.textContent = strokeExpanded ? "Thu gọn" : "Mở rộng";' in MODULE
    assert 'toggle.setAttribute("aria-expanded"' in MODULE
    # Khong co thong tin net thi an ca nut, khong de nut chet.
    assert "box.classList.toggle(\"hidden\", !hasStrokeInfo);" in MODULE
