"""Regression: mat truoc chi cach viet, Minimal an dap an, hang cham tren vung viet.

Goc loi: PR #281 (2c14cde) ep meaningShown=true khi Minimal + dua hang
cham xuong duoi vung viet; PR #283 bo luoi hai cot nhung khong khoi
phuc hai diem nay. Test cu ma hoa sai spec (assert meaningShown=
minimalMode, grade row below mainGrid) nen khong bat duoc.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
]


def _texts():
    return [(f, f.read_text(encoding="utf-8")) for f in FILES]


def test_minimal_does_not_auto_show_answer():
    for f, s in _texts():
        assert "meaningShown = minimalMode" not in s, f
        assert "if (minimalMode && curWord()) { meaningShown = true" not in s, f
        assert "meaningShown = false;" in s, f


def test_front_scrubs_romaji_meaning_and_single_reading_copy():
    for f, s in _texts():
        assert 'romaEl.textContent = "…";' in s, f
        assert 'meanEl.textContent = "…";' in s, f
        assert s.count('class="copy-btn') == 1, f
        assert 'data-copy-field="reading"' in s, f
        for field in ("written", "romaji", "meaning"):
            assert f'data-copy-field="{field}"' not in s, (f, field)
        assert "answerReading" not in s, f  # cach doc thay the, khong ca hai


def test_grade_row_between_reading_card_and_writing():
    for f, s in _texts():
        face = s.index('id="wordFace"')
        grade = s.index('id="studyButtonRow"')
        write = s.index('id="writeCol"')
        assert face < grade < write, f
        assert "body.study-minimal #studyButtonRow { display: none" not in s, f


def test_front_written_form_keeps_kanji_never_reading_fallback():
    """Production 11/12: mat truoc thieu kanji (hien kana cach doc).

    Mat truoc phai la written_form day du; thieu written_form thi …
    chu tuyet doi khong fallback reading. Chi khi hien dap an cach
    doc kana moi thay the o hang chinh.
    """
    for f, s in _texts():
        assert "function frontWrittenForm(w)" in s, f
        assert "function revealedReadingForm(w)" in s, f
        assert "wf.textContent = frontWrittenForm(w)" in s, f
        assert "wf.textContent = w.written_form" not in s, f
        assert "var reading = w.reading" not in s, f


def test_cache_delta_preserves_written_form_and_sw_bumped():
    offline = (ROOT / "frontend/assets/offline-data.js").read_text(encoding="utf-8")
    assert "written_form" in offline and "merged[f] = it[f]" in offline
    assert "prev[f]" in offline  # delta thieu/rong khong ghi de mat kanji
    gen_sw = (ROOT / "tools/gen-sw.py").read_text(encoding="utf-8")
    assert "CACHE = 'marubatsu-v5'" in gen_sw  # prod khong ket shell cu


def test_front_word_centered_horizontally():
    """Mat truoc can giua ngang moi che do; tu dai xuong hang van giua."""
    for f, s in _texts():
        assert ".word-form-row { display: flex; align-items: center; justify-content: center;" in s, f
        assert "text-align: center; }" in s, f


def test_next_word_always_visible_clickable_before_grade():
    """Chu tich bo hide 11/12 23:57: Tu tiep theo luon hien, bam
    duoc chua cham; Da thuoc tu sang, Chua/50-50/Quen o lai."""
    for f, s in _texts():
        assert "next-visible" not in s, f
        assert "#nextWord { flex: none; height: 34px; padding: 0 12px; font-size: 13.5px; }" in s, f
        assert "nx.disabled = curIdx >= words.length - 1" in s, f
        assert "scheduleGradeAdvance(w, grade)" in s, f
        assert "cancelGradeAdvance()" in s, f
