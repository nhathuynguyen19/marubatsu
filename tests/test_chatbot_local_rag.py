"""Regression chatbot local RAG (Chu tich duyet 16:18 13/12/2026).

Exact sequence loi thuan (Node): dung chi muc tu catalog cong khai
(loai xoa mem) -> hoi tu/ngu phap/kanji/FAQ dung ban ghi + trich dan
-> cau bay bia duoi nguong khong goi model -> request provider
OpenAI-compatible chi chua key o Authorization, khong lo vao body
-> hau kiem tu Nhat la ngoai context -> fallback ly do key/CORS/quota.
Kiem tinh: key khong gui toi Marubatsu (khong endpoint chat phia
server), render textContent (khong innerHTML voi noi dung model),
chi muc chi tao khi bat (opt-in), tat xoa DB.
"""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHATBOT_JS = ROOT / "frontend/assets/chatbot.js"

HARNESS = r"""
const c = require(process.argv[1]);
const catalog = {
  courses: [{ id: "c1", code: "A2-2" }],
  lessons: [{ id: "l1", course_id: "c1", lesson_number: 3,
              book_type: "katsudoo", name: "Mua sam" }],
  words: [
    { id: "w1", lesson_id: "l1", written_form: "雑誌", reading: "ざっし",
      meaning: "tạp chí" },
    { id: "w2", lesson_id: "l1", written_form: "削除", reading: "さくじょ",
      meaning: "xóa", is_deleted: true }
  ],
  occurrences: [{ lesson_id: "l1", word_id: "w1" }],
  grammar_points: [{ id: "g1", lesson_id: "l1", title: "〜てもいい",
    pattern: "Vて + もいい", meaning_vi: "được phép",
    formula: "V-te mo ii", usage: "Xin phép",
    examples_list: [{ sentence_jp: "入ってもいいですか",
      reading: "はいってもいいですか",
      meaning_vi: "Tôi vào được không?" }] }]
};
const kanji = [{ character: "誌", on_reading: "シ", kun_reading: "",
  meaning: "ghi chép", han_viet: "Chí", stroke_count: 14 }];
const docs = c.buildDocs(catalog, kanji, [{ id: "f1", topic: "Nhóm động từ", summary: "chia thể" }]);
const idx = c.buildIndex(docs);
const ask = (q) => c.search(idx, q, 3);
const hitsWord = ask("雑誌 nghĩa là gì");
const req = c.providerRequest(
  { baseUrl: "https://openrouter.ai/api/v1/", model: "m-free",
    apiKey: "SECRET-KEY" }, "雑誌 nghĩa là gì", hitsWord);
console.log(JSON.stringify({
  docIds: docs.map(d => d.id),
  wordTop: hitsWord[0].doc.id,
  wordCite: c.citations(hitsWord)[0],
  meaningTop: ask("tap chi")[0].doc.id,
  grammarTop: ask("〜てもいい dùng khi nào")[0].doc.id,
  kanjiTop: ask("誌 Hán Việt")[0].doc.id,
  faqTop: ask("đăng nhập thế nào")[0].doc.id,
  trapRelevant: c.relevant(ask("xyzqq không tồn tại")),
  trapAnswer: c.templateAnswer(ask("xyzqq không tồn tại")),
  template: c.templateAnswer(hitsWord),
  reqUrl: req.url,
  reqAuth: req.options.headers.Authorization,
  reqBodyHasKey: req.options.body.includes("SECRET-KEY"),
  reqBodyHasContext: req.options.body.includes("雑誌"),
  foreignInvented: c.hasForeignJapanese("雑誌は面白いです", hitsWord),
  foreignClean: c.hasForeignJapanese("雑誌（ざっし）は tạp chí です", hitsWord),
  parseOk: c.parseProviderResponse(
    { choices: [{ message: { content: "  đáp án  " } }] }),
  parseEmpty: c.parseProviderResponse({ choices: [] }),
  fb401: c.fallbackReason(null, 401),
  fb429: c.fallbackReason(null, 429),
  fbCors: c.fallbackReason(new TypeError("Failed to fetch"), 0),
  hrefs: Object.fromEntries(docs.map(d => [d.type, d.href])),
  faqHrefs: docs.filter(d => d.type === "faq").map(d => d.href),
  providers: c.PROVIDERS.map(p => p.id)
}));
"""


@pytest.fixture(scope="module")
def result():
    node = shutil.which("node")
    if not node:
        pytest.skip("node khong co")
    proc = subprocess.run(
        [node, "-e", HARNESS, str(CHATBOT_JS)],
        capture_output=True, text=True, timeout=60,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_index_excludes_soft_deleted(result):
    assert "word:w1" in result["docIds"]
    assert "word:w2" not in result["docIds"]


def test_retrieval_hits_and_citations(result):
    assert result["wordTop"] == "word:w1"
    assert result["meaningTop"] == "word:w1"
    assert result["grammarTop"] == "grammar:g1"
    assert result["kanjiTop"] == "kanji:誌"
    assert result["faqTop"].startswith("faq:")
    assert result["wordCite"]["label"].startswith("Từ: 雑誌")
    assert result["wordCite"]["href"].startswith("/lookup")
    assert "tạp chí" in result["template"]


def test_trap_question_not_relevant_no_model(result):
    assert result["trapRelevant"] is False
    assert "chưa tìm thấy" in result["trapAnswer"]


def test_provider_request_key_only_in_auth_header(result):
    assert result["reqUrl"] == "https://openrouter.ai/api/v1/chat/completions"
    assert result["reqAuth"] == "Bearer SECRET-KEY"
    assert result["reqBodyHasKey"] is False
    assert result["reqBodyHasContext"] is True
    assert "custom" in result["providers"]


def test_hallucination_postcheck(result):
    assert result["foreignInvented"] == "面白"
    assert result["foreignClean"] is None


def test_parse_and_fallback_reasons(result):
    assert result["parseOk"] == "đáp án"
    assert result["parseEmpty"] is None
    assert "key" in result["fb401"]
    assert "quota" in result["fb429"]
    assert "CORS" in result["fbCors"]


def test_static_safety_invariants():
    src = CHATBOT_JS.read_text(encoding="utf-8")
    # Key khong gui toi Marubatsu: khong endpoint chat phia server,
    # khong dua key vao localStorage/sessionStorage/sync.
    assert "/chat/ask" not in src
    assert "localStorage.setItem" in src  # chi co co bat/tat
    assert src.count("localStorage.setItem") == 1
    assert "ENABLED_KEY, '1'" in src
    assert "sessionStorage" not in src
    # Render noi dung bang textContent; innerHTML chi icon tinh cua FAB.
    assert src.count(".innerHTML") == 1
    assert "renderAnswerWithCites(thinking, answer, cites)" in src
    assert "createTextNode(part)" in src
    # Opt-in: chi muc chi dung khi bat; tat xoa DB + key phien.
    assert "enableChat" in src and "deleteDb" in src
    assert "sessionKey = ''" in src
    # Ma hoa key luu tren may bang AES-GCM khoa non-extractable.
    assert "AES-GCM" in src and "generateKey" in src
    # Layout nap chatbot tren trang chinh.
    layout = (ROOT / "frontend/src/layout.html").read_text(encoding="utf-8")
    assert "assets/chatbot.js" in layout


def test_citation_deep_links_each_type(result):
    """Chip trich dan click toi dung vi tri: route + query/id tung loai."""
    hrefs = result["hrefs"]
    assert hrefs["word"] == "/lookup?q=%E9%9B%91%E8%AA%8C&word=w1"
    assert hrefs["grammar"].startswith("/grammar?q=") and hrefs["grammar"].endswith("&id=g1")
    assert hrefs["kanji"] == "/kanji?q=%E8%AA%8C"
    assert hrefs["foundation"].startswith("/foundations?q=") and hrefs["foundation"].endswith("&id=f1")
    # Bai hoc dung deep link study san co (tu dau bai + focus the hoc)
    assert hrefs["lesson"] == "/study?word=w1&lesson=l1&course=c1&type=word&focus=studyCard"
    assert "/login" in result["faqHrefs"] and "/ranking" in result["faqHrefs"]


def test_target_pages_accept_deep_link_params():
    """Trang dich doc q/id, mo modal/to sang dung muc; fallback search san."""
    content = ROOT / "frontend/src/content"
    lookup = (content / "lookup/index.html").read_text(encoding="utf-8")
    grammar = (content / "grammar/index.html").read_text(encoding="utf-8")
    kanji = (content / "kanji/index.html").read_text(encoding="utf-8")
    foundations = (content / "foundations/index.html").read_text(encoding="utf-8")
    assert "deepParams.get('q')" in lookup and "deepWordId" in lookup
    assert "deepGrammarId" in grammar and "openGrammarModal(deepPoint" in grammar
    assert "deepKanjiQ" in kanji and "openModal(deepK)" in kanji
    assert "deepFoundationId" in foundations and "openModal(deepItem" in foundations
    js = CHATBOT_JS.read_text(encoding="utf-8")
    # Model chi ghi [n]; client gan link that, khong innerHTML noi dung model
    assert "renderAnswerWithCites" in js
