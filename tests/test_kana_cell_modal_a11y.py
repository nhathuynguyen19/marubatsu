"""Bảng chữ cái: tên truy cập đầy đủ + modal dialog a11y.

Ô kana trong bảng chỉ ghi nguyên âm cột (か -> "a") nên tên truy cập
mặc định "か a" gây hiểu nhầm cho trình đọc màn hình; modal chi tiết
chưa có ngữ nghĩa dialog/focus/Escape.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KANA = (ROOT / "frontend/src/content/kana/index.html").read_text(encoding="utf-8")

ROMAJI = {}
for line in re.findall(r"'([^']+)':'([^']+)'", KANA.split("KANA_ROMAJI = {")[1].split("};")[0]):
    ROMAJI[line[0]] = line[1]

CELL = re.compile(
    r'<button type="button" class="kana-cell[^"]*" data-kana="(?P<kana>[^"]+)" '
    r'data-romaji="[^"]+" data-script="(?P<script>[^"]+)"(?P<attrs>[^>]*)>'
    r'<span class="block font-jp[^"]*"(?P<span_attrs>[^>]*)>'
)


def test_every_kana_cell_has_full_romaji_accessible_name_and_lang():
    cells = list(CELL.finditer(KANA))
    assert len(cells) == 92
    for m in cells:
        kana, script = m.group("kana"), m.group("script")
        expected = f'aria-label="{kana}, {ROMAJI[kana]}, {script}. Bấm để nghe và xem nét"'
        assert expected in m.group("attrs"), kana
        assert 'aria-pressed="false"' in m.group("attrs"), kana
        assert 'lang="ja"' in m.group("span_attrs"), kana


def test_kana_modal_is_dialog_with_focus_escape_trap_return():
    assert 'id="kanaModal"' in KANA
    modal = re.search(r'<div id="kanaModal"([^>]*)>', KANA).group(1)
    assert 'role="dialog"' in modal
    assert 'aria-modal="true"' in modal
    assert 'aria-labelledby="modalRomaji"' in modal
    assert 'aria-describedby="modalStrokeCount"' in modal
    # Mở: nhớ ô đã bấm, focus nút đóng; Escape đóng; Tab giữ trong modal;
    # đóng trả focus về ô kana và bỏ aria-pressed khi chọn ô khác.
    assert "lastKanaCell = cell" in KANA
    assert "document.getElementById('kanaModalClose').focus()" in KANA
    assert "e.key === 'Escape'" in KANA
    assert "e.key !== 'Tab'" in KANA
    assert "lastKanaCell.focus()" in KANA
    assert "setAttribute('aria-pressed', 'true')" in KANA
    assert "setAttribute('aria-pressed', 'false')" in KANA
