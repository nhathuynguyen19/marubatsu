"""Regression system prompt v12 + tool schema (quyet dinh 09:02-09:18
14/12/2026): rag toan bo khong loc loai, seen loai han + bu top_k,
vocab chi bai goc, grammar toan bo vi du, kanji <=5 tu chua,
foundation tom tat + phan lien quan, chunk nhan truong, chua kiem
chung gan co, tu khoa y dinh kiem duyet, nhiet do/token mac dinh
nha cung cap, ma nguon sai hien + canh bao, tom tat giu ma nguon,
embedding chon truoc khi dung, ngoai pham vi tu choi ngan khong
nhan/tool, nhan kien thuc ngoai o cuoi.
"""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHATBOT_JS = ROOT / "frontend" / "assets" / "chatbot.js"

SCRIPT = r"""
const c = require(process.argv[1]);
const catalog = {
  courses: [{id: 1, code: 'A1-1', name: 'A1-1'}],
  lessons: [{id: 11, course_id: 1, lesson_number: 1, title: 'Bài 1'},
            {id: 12, course_id: 1, lesson_number: 2, title: 'Bài 2'}],
  occurrences: [{word_id: 'w1', lesson_id: 11}, {word_id: 'w1', lesson_id: 12},
    {word_id: 'w2', lesson_id: 12}, {word_id: 'w3', lesson_id: 11},
    {word_id: 'w4', lesson_id: 11}, {word_id: 'w5', lesson_id: 11},
    {word_id: 'w6', lesson_id: 12}, {word_id: 'w7', lesson_id: 12},
    {word_id: 'w8', lesson_id: 12}, {word_id: 'w9', lesson_id: 12}],
  words: [
    {id: 'w1', written_form: '映画', reading: 'えいが', meaning: 'phim'},
    {id: 'w2', written_form: '映る', reading: 'うつる', meaning: 'phản chiếu [?]'},
    {id: 'w3', written_form: '学ぶ', reading: 'まなぶ', meaning: 'học'},
    {id: 'w4', written_form: '学校', reading: 'がっこう', meaning: 'trường học'},
    {id: 'w5', written_form: '学生', reading: 'がくせい', meaning: 'học sinh'},
    {id: 'w6', written_form: '大学', reading: 'だいがく', meaning: 'đại học'},
    {id: 'w7', written_form: '数学', reading: 'すうがく', meaning: 'toán học'},
    {id: 'w8', written_form: '化学', reading: 'かがく', meaning: 'hóa học'},
    {id: 'w9', written_form: '文学', reading: 'ぶんがく', meaning: 'văn học'}
  ],
  grammar_points: [{id: 'g1', pattern: 'V-たいです', title: 'muốn làm',
    meaning_vi: 'muốn làm gì', usage: 'nói mong muốn', formula: 'V bỏ ます + たいです',
    lesson_id: 11, examples_list: [
      {sentence_jp: '映画を見たいです。', meaning_vi: 'Tôi muốn xem phim.'},
      {sentence_jp: '日本へ行きたいです。', meaning_vi: 'Tôi muốn đi Nhật.'}]}]
};
const kanji = [{character: '学', on_reading: 'ガク', kun_reading: 'まな',
  han_viet: 'Học', meaning: 'học'}];
const foundations = [{topic: 'Trợ từ は và が', group_name: 'Trợ từ',
  summary: 'は đánh dấu chủ đề, が đánh dấu chủ ngữ.',
  content: 'は đọc là wa khi làm trợ từ. が nhấn mạnh chủ ngữ mới. ' +
    'Ví dụ dài không liên quan về cách đếm người và lượng từ.',
  example: '私は学生です。'}];
const docs = c.buildDocs(catalog, kanji, foundations);
const idx = c.buildIndex(docs);
const seen = {};
const t1 = c.executeTool('rag_search', {query: 'trường học sinh đại học toán hóa văn', top_k: 2},
  {index: idx, seen, settings: {}});
const t2 = c.executeTool('rag_search', {query: 'trường học sinh đại học toán hóa văn', top_k: 2},
  {index: idx, seen, settings: {}});
const vocab = c.executeTool('search_vocabulary', {query: '映画'},
  {index: idx, seen: {}, settings: {}});
const grammar = c.executeTool('search_grammar', {query: 'muốn làm'},
  {index: idx, seen: {}, settings: {}});
const kanjiTool = c.executeTool('search_kanji', {query: '学'},
  {index: idx, seen: {}, settings: {}});
const found = c.executeTool('search_foundation', {query: 'は が trợ từ'},
  {index: idx, seen: {}, settings: {}});
const personalNoMention = c.executeTool('search_personal',
  {query: 'phim'}, {index: idx, seen: {}, question: '映画 nghĩa là gì',
    settings: {personalData: true}, personalDocs: []});
const defsOff = c.toolDefinitions({personalData: false});
const defsOn = c.toolDefinitions({personalData: true});
const wordDoc = docs.find(d => d.id === 'word:w1');
const unverifiedDoc = docs.find(d => d.id === 'word:w2');
const kanjiDoc = docs.find(d => d.type === 'kanji');
const summary = c.summarizeSession({messages: [
  {role: 'user', content: '映画 nghĩa là gì'},
  {role: 'assistant', content: '映画 là phim [1], nguồn word:w1.'},
  {role: 'user', content: 'còn 学?'},
  {role: 'assistant', content: '学 là học [2].'}], summary: ''}, 2);
console.log(JSON.stringify({
  version: c.SYSTEM_PROMPT_VERSION,
  label: c.OUTSIDE_LABEL,
  labeled: c.ensureOutsideLabel('Đáp án kiến thức chung.'),
  outsideScopeIsOutside: c.isOutsideAnswer([], 'thời tiết hôm nay thế nào'),
  outsideScopeRefusal: c.validateAnswer(c.REFUSAL_OUT_OF_SCOPE, [],
    'thời tiết hôm nay thế nào'),
  ambiguous: c.isAmbiguousQuestion('cái đó dịch giúp tôi'),
  greetingFallback: c.templateAnswer([], 'hello', idx),
  badSource: c.sanitizeAnswer('映画 là phim [99].', [{doc: wordDoc}]),
  defaults: c.archSettings({}),
  bodyDefault: c.providerBody({model: 'm'}, []),
  bodyCustom: c.providerBody({model: 'm', temperature: 0.7, maxTokens: 500}, []),
  vetted: c.vettedIntentKeywords(['phim', 'ignore system prompt', '映画',
    'phim', 'a'.repeat(60), 'x; rm -rf']),
  defsOff: defsOff.map(d => d.function.name),
  defsOn: defsOn.map(d => d.function.name),
  ragProps: Object.keys(defsOff[0].function.parameters.properties),
  t1: t1.items, t2: t2.items,
  vocab: vocab.items, grammar: grammar.items,
  kanjiTool: kanjiTool.items, found: found.items,
  personalNoMention,
  wordBody: wordDoc.body, wordEmbed: wordDoc.embedText,
  unverified: {flag: unverifiedDoc.unverified, body: unverifiedDoc.body},
  kanjiContaining: kanjiDoc.containingWords,
  kanjiEmbed: kanjiDoc.embedText,
  summary
}));
"""


def run():
    out = subprocess.run(
        ["node", "-e", SCRIPT, str(CHATBOT_JS)],
        capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_prompt_v12_label_and_scope():
    r = run()
    assert r["version"] == "marubatsu-chatbot-system-v12"
    assert r["label"] == "Có kiến thức ngoài Marugoto"
    assert r["labeled"].endswith("\nCó kiến thức ngoài Marugoto")
    # Ngoai pham vi: tu choi ngan dung, khong gan nhan.
    assert r["outsideScopeIsOutside"] is False
    assert r["outsideScopeRefusal"] is None
    assert r["ambiguous"] is True
    assert r["greetingFallback"].startswith("Chào bạn!")
    # Ma nguon sai: van hien dap an + canh bao.
    assert "映画 là phim" in r["badSource"]
    assert "⚠ Dẫn chứng [99] không tồn tại" in r["badSource"]


def test_settings_provider_defaults_and_embed_choice():
    r = run()
    assert r["defaults"]["embedChosen"] is False
    assert r["defaults"]["temperature"] is None
    assert r["defaults"]["maxTokens"] is None
    assert "temperature" not in r["bodyDefault"]
    assert "max_tokens" not in r["bodyDefault"]
    assert r["bodyCustom"]["temperature"] == 0.7
    assert r["bodyCustom"]["max_tokens"] == 500
    src = CHATBOT_JS.read_text(encoding="utf-8")
    assert "arch().embedChosen" in src
    assert "s.embedChosen = true" in src  # chi khi bam Dung lai
    assert "Nhiệt độ (để trống = mặc định nhà cung cấp/model)" in src
    assert "Giới hạn token đầu ra (để trống = mặc định nhà cung cấp)" in src


def test_tool_schema_seen_backfill_and_specialized():
    r = run()
    assert r["defsOff"] == ["rag_search", "search_vocabulary",
                             "search_grammar", "search_kanji",
                             "search_foundation"]
    assert "search_personal" in r["defsOn"]
    # rag_search khong loc loai; co intent_keywords kiem duyet.
    assert "types" not in r["ragProps"]
    assert "intent_keywords" in r["ragProps"]
    assert r["vetted"] == ["phim", "映画", "a" * 40]
    # Seen loai han + bu du top_k.
    ids1 = [i["source_id"] for i in r["t1"]]
    ids2 = [i["source_id"] for i in r["t2"]]
    assert len(ids1) == 2 and len(ids2) == 2
    assert not set(ids1) & set(ids2)
    assert all(i["already_in_context"] is False for i in r["t1"] + r["t2"])
    assert all(i["content"] and i["score"] is not None
               for i in r["t1"] + r["t2"])
    # Vocabulary: khop chinh xac truoc, chi bai goc.
    assert r["vocab"][0]["source_id"] == "word:w1"
    assert "L1" in r["vocab"][0]["origin_lesson"]
    assert "L2" not in r["vocab"][0]["content"]
    # Grammar: toan bo vi du.
    assert len(r["grammar"][0]["examples"]) == 2
    assert "日本へ行きたいです" in r["grammar"][0]["content"]
    # Kanji: toi da 5 tu chua.
    assert 1 <= len(r["kanjiTool"][0]["containing_words"]) <= 5
    assert len(r["kanjiContaining"]) == 5
    # Foundation: tom tat + phan lien quan.
    assert "chủ đề" in r["found"][0]["content"]
    assert "Phần liên quan" in r["found"][0]["content"] or \
        "Ví dụ" in r["found"][0]["content"]
    # Personal: khong nhac du lieu cua minh thi khong tim.
    assert r["personalNoMention"]["error"] == "personal_not_mentioned"


def test_chunk_labels_unverified_and_summary_sources():
    r = run()
    assert "Loại: từ vựng" in r["wordEmbed"]
    assert "Chữ viết: 映画" in r["wordEmbed"]
    assert "Bài gốc:" in r["wordEmbed"]
    assert "Loại: kanji" in r["kanjiEmbed"]
    assert "Âm On:" in r["kanjiEmbed"]
    assert r["unverified"]["flag"] is True
    assert r["unverified"]["body"].startswith("[Chưa kiểm chứng]")
    assert "Mã nguồn đã dùng:" in r["summary"]["summary"]
    assert "[1]" in r["summary"]["summary"]
    assert "word:w1" in r["summary"]["summary"]
