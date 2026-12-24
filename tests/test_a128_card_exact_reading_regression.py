"""A128: flip/hold shows the exact reading of the face form.

President 24/12/2026: todoku flipped to todokimasu, taberu flipped
to taberu/tabemasu... A126 merged variant readings into one root
(reading = .../... or only the masu form). The card main reading,
romaji, Listen/TTS and Copy must use the exact reading of the
written form on the face. President 24/12/2026 (later, superseding hide-only): study card
has a "Xem dạng" button immediately left of Listen; it opens a
modal with exactly two columns Dạng | Từ and no meaning. Inline
forms row (study) and forms line (lookup modal) stay hidden. Data
(aliases, variant_meanings) is kept untouched.
"""
import json
import pathlib
import re
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
STUDY_SRC = (ROOT / "frontend/src/content/study/index.html").read_text(encoding="utf-8")
STUDY_GEN = (ROOT / "frontend/index.html").read_text(encoding="utf-8")
LOOKUP_SRC = (ROOT / "frontend/src/content/lookup/index.html").read_text(encoding="utf-8")
LOOKUP_GEN = (ROOT / "frontend/tra-cuu.html").read_text(encoding="utf-8")

CASES = [
    # President live examples (production data after A126).
    ({"written_form": "届く", "reading": "とどきます",
      "dictionary_form": "届く", "dictionary_reading": "とどく",
      "part_of_speech": "verb-1", "aliases": "とどきます/届きます"},
     "とどく"),
    ({"written_form": "食べる",
      "reading": "たべます/たべましょう/たべました/たべる/たべたい/たべない/たべません/たべられない",
      "dictionary_form": "食べる", "dictionary_reading": "たべる",
      "part_of_speech": "verb-2",
      "aliases": "食べます/たべます/食べたい/たべる"},
     "たべる"),
    # Sampled merged verbs / adjectives.
    ({"written_form": "分かる", "reading": "わかりました/わかりません/わかる/わかります/わからない",
      "dictionary_form": "分かる", "dictionary_reading": "わかる",
      "part_of_speech": "verb-1", "aliases": ""}, "わかる"),
    ({"written_form": "綺麗", "reading": "きれい/きれい(な)/きれいな",
      "dictionary_form": "綺麗", "dictionary_reading": "きれい",
      "part_of_speech": "na-adj", "aliases": ""}, "きれい"),
    # Homograph root: main reading is the dictionary reading; the
    # other genuine readings move to the forms row, not deleted.
    ({"written_form": "家", "reading": "いえ/うち/か",
      "dictionary_form": "家", "dictionary_reading": "いえ",
      "part_of_speech": "noun", "aliases": "うち/いえ/～か/～家"}, "いえ"),
    # Already-exact data (post-repair) stays untouched.
    ({"written_form": "届く", "reading": "とどく",
      "dictionary_form": "届く", "dictionary_reading": "とどく",
      "part_of_speech": "verb-1", "aliases": "とどきます/届きます"}, "とどく"),
    # Custom word without dictionary fields: first segment only.
    ({"written_form": "猫", "reading": "ねこ/ねこちゃん"}, "ねこ"),
    ({"written_form": "猫", "reading": "ねこ"}, "ねこ"),
]


def _extract(text, name):
    m = re.search(r"function %s\(w\) \{.*?\n  \}" % name, text, re.S)
    assert m, name
    return m.group(0)


def test_exact_reading_logic_todoku_taberu_and_samples():
    node = shutil.which("node")
    assert node, "node required to execute the card reading logic"
    js = _extract(STUDY_SRC, "exactReadingForm") + """
const cases = %s;
for (const [w, want] of cases) {
  const got = exactReadingForm(w);
  if (got !== want) { console.error(w.written_form, got, want); process.exit(1); }
}
console.log('ok');
""" % json.dumps(CASES, ensure_ascii=False)
    out = subprocess.run([node, "-e", js], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_card_tts_copy_romaji_use_exact_reading_src_and_generated():
    for text in (STUDY_SRC, STUDY_GEN):
        assert "function exactReadingForm(w)" in text
        assert "japaneseOnlyText(exactReadingForm(w))" in text  # Listen/TTS
        assert 'exactReadingForm(w) || w.written_form' in text  # Copy reading
        assert "kanaToRomaji(exactReadingForm(w))" in text  # romaji
        # Inline forms stay hidden; forms only in Xem dạng modal.
        assert 'id="answerFormsRow"' not in text
        assert "answerForms" not in text
        assert "otherFormsText" not in text
        assert "Các thể / dạng khác" not in text
        cluster = text.index('id="cardCornerActions"')
        assert cluster < text.index('id="viewFormsBtn"', cluster) < text.index('id="listenBtn"', cluster)
        assert ">Xem dạng</span>" in text
        assert '<th scope="col">Dạng</th><th scope="col">Từ</th>' in text
        assert 'id="formsModalPosValue"' in text and "Loại từ:" in text
        assert "posLabel(w)" in text
        assert 'id="formsModal"' in text and 'role="dialog"' in text
        # Old merged-reading display paths are gone.
        assert 'var form = w && w.reading ? String(w.reading).trim() : "";' not in text
        assert "kanaToRomaji(w.reading" not in text


def test_lookup_kana_exact_forms_separate_search_keeps_variants():
    for text in (LOOKUP_SRC, LOOKUP_GEN):
        assert "function exactReadingForm(w)" in text
        assert "kana: exactReadingForm(w)" in text
        assert 'id="wordModalForms"' not in text
        assert "otherFormsText" not in text
        assert "Các thể / dạng khác" not in text
    # Search index still matches every merged variant / alias.
    assert "(w.reading || '') + ' ' + (w.aliases || '')" in LOOKUP_SRC


def test_variant_meanings_preserved_separate_from_standard_meaning():
    # Main meaning = standard-form Marugoto meaning only; removed
    # non-standard segments preserved in variant_meanings (forms
    # detail), listed in audit, reversible migration v45.
    schema = (ROOT / "app/schemas.py").read_text(encoding="utf-8")
    assert "variant_meanings: str | None = None" in schema
    migration = (ROOT / "alembic/versions/a128b2c3d4e5_v45_word_variant_meanings.py").read_text(encoding="utf-8")
    assert "variant_meanings" in migration and "def downgrade" in migration
    # Modal reads form/reading only, never variant meaning text.
    assert "JSON.parse(w.variant_meanings" in STUDY_SRC
    assert "add(formLabel(v.form, v.reading, w), v.form, v.reading)" in STUDY_SRC
    assert "v.meaning" not in STUDY_SRC
    # Lookup Xem dang modal (24/12/2026) reads form/reading only too.
    assert "JSON.parse(w.variant_meanings" in LOOKUP_SRC
    assert "add(formLabel(v.form, v.reading, w), v.form, v.reading)" in LOOKUP_SRC
    assert "v.meaning" not in LOOKUP_SRC
    chatbot = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")
    assert "w.variant_meanings" in chatbot
    assert "không phải nghĩa chuẩn" in chatbot


def test_xem_dang_modal_pos_label_logic():
    node = shutil.which("node")
    assert node
    m = re.search(r"    function posLabel\(w\) \{.*?\n    \}", STUDY_SRC, re.S)
    assert m
    js = m.group(0) + """
const cases = [
  [{part_of_speech:"verb-1"}, "Động từ nhóm 1"],
  [{part_of_speech:"verb-2"}, "Động từ nhóm 2"],
  [{part_of_speech:"verb-3"}, "Động từ nhóm 3"],
  [{part_of_speech:"i-adj"}, "Tính từ đuôi い"],
  [{part_of_speech:"na-adj"}, "Tính từ đuôi な"],
  [{part_of_speech:"noun"}, "Danh từ"],
  [{part_of_speech:null}, "Chưa xác định"],
  [{}, "Chưa xác định"],
];
for (const [w,want] of cases) if (posLabel(w)!==want) { console.error(w,posLabel(w),want); process.exit(1); }
console.log('ok');
"""
    out = subprocess.run([node, "-e", js], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_xem_dang_rows_deduped_standard_conjugation():
    """President 24/12/2026: duplicate form rows in Xem dạng modal.

    Alias kana (とどきます) must not repeat the variant row
    届きます（とどきます）; labels unique; standard conjugation set
    by POS with consistent kanji（kana）.
    """
    node = shutil.which("node")
    assert node
    start = STUDY_SRC.index("    function posLabel")
    end = STUDY_SRC.index("    function openFormsModal")
    js = "function exactReadingForm(w){return w.dictionary_reading||''}\n" + STUDY_SRC[start:end] + """
const cases = [
  {dictionary_form:'届く',dictionary_reading:'とどく',part_of_speech:'verb-1',
   aliases:'とどきます/届きます',
   variant_meanings:JSON.stringify([{form:'届きます',reading:'とどきます'},{form:'とどきます',reading:'とどきます'}])},
  {dictionary_form:'食べる',dictionary_reading:'たべる',part_of_speech:'verb-2',aliases:'たべます',
   variant_meanings:JSON.stringify([{form:'食べましょう',reading:'たべましょう'}])},
  {dictionary_form:'来る',dictionary_reading:'くる',part_of_speech:'verb-3'},
  {dictionary_form:'高い',dictionary_reading:'たかい',part_of_speech:'i-adj'},
  {dictionary_form:'静か',dictionary_reading:'しずか',part_of_speech:'na-adj',aliases:'しずかな/静かな'},
  {dictionary_form:'本',dictionary_reading:'ほん',part_of_speech:'noun',aliases:'ほん/本'},
];
for (const c of cases) {
  const r = wordFormRows(c);
  const labels = r.map(x=>x.label), words = r.map(x=>x.word);
  if (new Set(labels).size !== labels.length) { console.error('dup label', c.dictionary_form, r); process.exit(1); }
  if (new Set(words).size !== words.length) { console.error('dup word', c.dictionary_form, r); process.exit(1); }
}
const todoku = wordFormRows(cases[0]).map(x=>x.word);
if (!todoku.includes('届きます（とどきます）') || todoku.includes('とどきます')) { console.error(todoku); process.exit(1); }
if (todoku.length !== 11) { console.error('standard set size', todoku); process.exit(1); }
console.log('ok');
"""
    out = subprocess.run([node, "-e", js], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr + out.stdout


def test_close_forms_modal_outer_scope_for_render_word():
    """Hotfix 24/12/2026: renderWord() (outer scope) calls
    closeFormsModal on every card render. It was defined inside the
    UI-bind block, so every renderWord threw ReferenceError: card
    stuck on the previous word, load chain fell into the stale-data
    notice. Definition must be outer-scope (2-space), exactly once,
    before renderWord, in src and generated pages."""
    for text in (STUDY_SRC, STUDY_GEN):
        assert text.count("function closeFormsModal(") == 1
        assert "\n  function closeFormsModal(" in text
        assert "\n    function closeFormsModal(" not in text
        assert text.index("  function closeFormsModal(") < text.index("  function renderWord()")
        assert text.count("closeFormsModal(false)") >= 2


def test_lookup_xem_dang_button_cluster_outermost_right_status_swapped():
    """President 24/12/2026: Lookup rows get a Xem dang button; the
    button cluster moves to the outermost right and the status div
    swaps position (before the cluster) so clusters align vertically
    across rows regardless of status text length."""
    for text in (LOOKUP_SRC, LOOKUP_GEN):
        # Xem dang pill immediately left of Listen (speak) in the cluster.
        assert 'class="row-act row-forms" data-act="forms"' in text
        assert ">Xem dạng</button>" in text
        assert text.index('data-act="forms"') < text.index('data-act="speak"')
        assert text.index('data-act="speak"') < text.index('data-act="detail"')
        assert text.index('data-act="detail"') < text.index('data-act="study"')
        # Status order-2, actions order-3 outermost right (justify-end
        # on the mobile second line too); old md swap is gone.
        assert 'class="word-status order-2 shrink-0' in text
        assert 'class="word-actions order-3 basis-full md:basis-auto shrink-0 flex items-center justify-end' in text
        assert "word-status order-2 md:order-3" not in text
        assert "order-3 md:order-2 basis-full" not in text
        # Modal: POS + exactly two columns Dang | Tu, no meaning.
        assert 'id="formsModal"' in text and 'role="dialog"' in text
        assert '<th scope="col">Dạng</th><th scope="col">Từ</th>' in text
        assert 'id="formsModalPosValue"' in text and "Loại từ:" in text
        assert "posLabel(w)" in text and "wordFormRows(w)" in text
        assert "openFormsModal(row, btn)" in text
        # Row data carries the fields the modal needs.
        assert "li._formsWord = w;" in text
        for field in ("dictionary_form", "dictionary_reading",
                      "part_of_speech", "variant_meanings", "aliases"):
            assert field + ": w." + field in text
