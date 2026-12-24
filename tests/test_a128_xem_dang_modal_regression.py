"""A128 Xem dang: button immediately left of Listen opens a modal
with a 2-column table (form label | inflected word), no meaning.

President 24/12/2026 supersedes hide-only: forms are viewed
separately via the Xem dang button + modal, never mixed into the
card flip reading.
"""
import json
import pathlib
import re
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
STUDY_SRC = (ROOT / "frontend/src/content/study/index.html").read_text(encoding="utf-8")
STUDY_GEN = (ROOT / "frontend/index.html").read_text(encoding="utf-8")

CASES = [
    ({"dictionary_form": "届く", "dictionary_reading": "とどく",
      "written_form": "届く", "reading": "とどく", "part_of_speech": "verb-1"},
     [["Thể từ điển", "届く"], ["Thể ます", "届きます"], ["Thể ない", "届かない"],
      ["Thể te", "届いて"], ["Thể ta", "届いた"]]),
    ({"dictionary_form": "食べる", "dictionary_reading": "たべる",
      "written_form": "食べる", "reading": "たべる", "part_of_speech": "verb-2"},
     [["Thể từ điển", "食べる"], ["Thể ます", "食べます"], ["Thể ない", "食べない"],
      ["Thể te", "食べて"], ["Thể ta", "食べた"]]),
    ({"dictionary_form": "勉強する", "dictionary_reading": "べんきょうする",
      "written_form": "勉強する", "reading": "べんきょうする", "part_of_speech": "verb-3"},
     [["Thể từ điển", "勉強する"], ["Thể ます", "勉強します"], ["Thể ない", "勉強しない"],
      ["Thể te", "勉強して"], ["Thể ta", "勉強した"]]),
    ({"dictionary_form": "高い", "dictionary_reading": "たかい",
      "written_form": "高い", "reading": "たかい", "part_of_speech": "i-adj"},
     [["Thể từ điển", "高い"], ["Phủ định", "高くない"], ["Quá khứ", "高かった"]]),
    ({"dictionary_form": "静か", "dictionary_reading": "しずか",
      "written_form": "静か", "reading": "しずか", "part_of_speech": "na-adj"},
     [["Thể từ điển", "静かだ"], ["Lịch sự", "静かです"], ["Phủ định", "静かじゃない"]]),
    ({"dictionary_form": "猫", "dictionary_reading": "ねこ",
      "written_form": "猫", "reading": "ねこ", "part_of_speech": "noun"}, []),
]


def _extract(text, name):
    m = re.search(r"function %s\(w\) \{.*?\n  \}" % name, text, re.S)
    assert m, name
    return m.group(0)


def test_forms_rows_by_pos():
    node = shutil.which("node")
    assert node, "node required"
    js = _extract(STUDY_SRC, "exactReadingForm") + _extract(STUDY_SRC, "formsRowsFor") + """
const cases = %s;
for (const [w, wantHead] of cases) {
  const got = formsRowsFor(w);
  if (JSON.stringify(got.slice(0, wantHead.length)) !== JSON.stringify(wantHead)) {
    console.error(w.dictionary_form, JSON.stringify(got)); process.exit(1);
  }
  for (const row of got) if (row.length !== 2) { console.error('not 2col', row); process.exit(1); }
}
console.log('ok');
""" % json.dumps(CASES, ensure_ascii=False)
    out = subprocess.run([node, "-e", js], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_button_left_of_listen_and_modal_two_columns_no_meaning():
    for text in (STUDY_SRC, STUDY_GEN):
        assert text.index('id="formsBtn"') < text.index('id="listenBtn"')
        assert ">Xem dạng</span>" in text
        assert 'id="formsModal"' in text and 'id="formsTable"' in text
        assert "<th scope=\"col\">Thể / dạng</th>" in text
        assert "<th scope=\"col\">Từ</th>" in text
        # No meaning column in the forms modal table.
        table = text[text.index('id="formsTable"'):text.index('id="formsTable"') + 400]
        assert "Nghĩa" not in table
        assert "function formsRowsFor(w)" in text
        assert "function openFormsModal()" in text
