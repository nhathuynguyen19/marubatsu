"""A128: card flip/hold shows exact reading of the face form only.

President 24/12: todoku flipped to todokimasu, taberu flipped to
taberu/tabemasu. Merged reading (A126) is the forms list, not the
face reading: when written_form is the dictionary form, the exact
reading is dictionary_reading; other forms render separately in
"Các thể khác" (study answer panel + lookup modal), never mixed
into flip reading, romaji, copy, or Listen/TTS.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
STUDY_FILES = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
    ROOT / "frontend/content-only/study.html",
]
LOOKUP_FILES = [
    ROOT / "frontend/src/content/lookup/index.html",
    ROOT / "frontend/tra-cuu.html",
    ROOT / "frontend/content-only/lookup.html",
]


def exact(written, reading, dict_form, dict_reading):
    """Mirror of exactReadingForm in study/lookup."""
    written = (written or "").strip()
    if dict_reading and written and written == (dict_form or "").strip():
        return dict_reading.strip()
    segs = [s.strip() for s in (reading or "").split("/") if s.strip()]
    if written and written in segs:
        return written
    return segs[0] if segs else (dict_reading or "")


def test_exact_reading_examples():
    assert exact("届く", "とどきます", "届く", "とどく") == "とどく"
    assert exact(
        "食べる",
        "たべます/たべましょう/たべました/たべる/たべたい/たべない/たべません/たべられない",
        "食べる",
        "たべる",
    ) == "たべる"
    assert exact("遅れる", "おくれます", "遅れる", "おくれる") == "おくれる"
    # Face is not the dictionary form: keep face reading.
    assert exact("運転", "うんてん", "運転する", "うんてんする") == "うんてん"
    # Kana face present among segments.
    assert exact("いる", "います/いません", "いる", "いる") == "いる"


def test_study_flip_tts_copy_use_exact_and_forms_separate():
    for f in STUDY_FILES:
        text = f.read_text(encoding="utf-8")
        assert "function exactReadingForm(w)" in text, f
        assert "function otherReadingForms(w)" in text, f
        assert "return exactReadingForm(w) || frontWrittenForm(w);" in text, f
        assert "japaneseOnlyText(exactReadingForm(w))" in text, f
        assert 'field === "reading" ? (exactReadingForm(w)' in text, f
        assert "kanaToRomaji(exactReadingForm(w))" in text, f
        assert 'id="answerForms"' in text, f
        assert '"Các thể khác: " + otherForms.join(" · ")' in text, f
        # Raw merged reading must not be the revealed form anymore.
        assert not re.search(
            r"function revealedReadingForm\(w\) \{\s*var form = w && w\.reading",
            text,
        ), f


def test_lookup_kana_exact_forms_separate():
    for f in LOOKUP_FILES:
        text = f.read_text(encoding="utf-8")
        assert "function exactReadingForm(w)" in text, f
        assert "kana: exactReadingForm(w)" in text, f
        assert 'id="wordModalForms"' in text, f
        assert "'Các thể khác: ' + d.forms" in text, f
