"""Regression BUG chatbot 15:43 15/12/2026 (Chu tich bao).

Exact-sequence: tra cuu ngu phap A2-3 lesson 1-10 ra 7 ket qua
(duong legacy RAG: nhan "Dang tra cuu Marubatsu" + nguyen van cau
hoi), completions 200 cham 19,91s roi loi nha cung cap, UI ghi
"Da tra cuu duoc 0 ket qua" mau thuan 7 ket qua tren thanh cong cu,
bam Thu lai khong lam gi/khong tien trien.

Yeu cau: mot nguon su that so ket qua cho ca legacy/tool, retry
dung lai ket qua da tra + co tien trien/khong im lang khi bi chan,
loi timeout/empty/stream-error-trong-200 bao dung ban chat, ca
model tra rong van co nut Thu lai.
"""
import json
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def run_node(script):
    proc = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_tool_result_count_one_source_legacy_and_tool():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
const hits7 = Array.from({length: 7}, (_, i) => ({doc: {id: 'g' + i}, score: 1}));
console.log(JSON.stringify({
  // Duong legacy: hits nam o run.hits, hitDocs rong -> van phai la 7.
  legacy: c.toolResultsState({usedTools: ['rag_search'], hits: hits7,
    hitDocs: null, toolResultCount: 7}),
  // Duong tool: hitDocs dedupe con 5 doc nhung thanh cong cu hien 7.
  tool: c.toolResultsState({usedTools: ['search_grammar'],
    hitDocs: Object.fromEntries(hits7.slice(0, 5).map(h => [h.doc.id, h])),
    toolResultCount: 7}),
  note: c.keptToolResultsNote(1, 7, 0),
}));
""")
    assert out["legacy"]["count"] == 7
    assert len(out["legacy"]["hits"]) == 7
    assert out["tool"]["count"] == 7
    assert "7 kết quả" in out["note"]
    assert "0 kết quả" not in out["note"]
    # Legacy ghi hitDocs/toolResultCount vao run (mot nguon su that),
    # showAskError doc qua toolResultsState thay vi chi hitDocs.
    legacy = SRC.split("function askLegacy")[1].split("function appendInline")[0]
    assert "run.toolResultCount" in legacy
    assert "run.hitDocs" in legacy
    body = SRC.split("function showAskError")[1].split("function renderPartial")[0]
    assert "toolResultsState(run)" in body


def test_timeout_and_empty_classified_honestly():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
console.log(JSON.stringify({
  timeout: c.providerErrorInfo(0, null, 0, {kind: 'timeout', timeoutMs: 30000}),
  timeoutMsg: c.providerErrorMessage(
    c.providerErrorInfo(0, null, 0, {kind: 'timeout', timeoutMs: 30000})),
  empty: c.providerErrorInfo(0, null, 0, {kind: 'empty'}),
  emptyMsg: c.providerErrorMessage(c.providerErrorInfo(0, null, 0, {kind: 'empty'})),
  net: c.providerErrorInfo(0, null, 0),
}));
""")
    assert out["timeout"]["kind"] == "timeout"
    assert "quá lâu" in out["timeoutMsg"]
    assert "30 giây" in out["timeoutMsg"]
    assert "Thử lại" in out["timeoutMsg"]
    assert out["empty"]["kind"] == "empty"
    assert "rỗng" in out["emptyMsg"] and "Thử lại" in out["emptyMsg"]
    assert out["net"]["kind"] == "network"
    # providerFetch danh dau timeout ro rang, legacy khong con tran 20s
    # cat completions cham 19,91s nhu anh Network cua Chu tich.
    assert "e.kind = 'timeout'" in SRC or 'kind: \'timeout\'' in SRC
    assert "providerFetch(run, req, 20000)" not in SRC


def test_stream_error_inside_http_200_is_provider_error():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
console.log(JSON.stringify({
  e429: c.providerStreamError({error: {code: 429, message: 'rate limited',
    metadata: {retry_after_seconds: 9}}}),
  e503: c.providerStreamError({error: {code: '503', message: 'busy'}}),
  eNoCode: c.providerStreamError({error: {message: 'boom'}}),
  ok: c.providerStreamError({choices: [{delta: {content: 'hi'}}]}),
  none: c.providerStreamError(null),
}));
""")
    assert out["e429"]["status"] == 429
    assert out["e429"]["provider"] is True
    assert out["e429"]["retryAfterMs"] == 9000
    assert out["e503"]["status"] == 503
    assert out["eNoCode"]["provider"] is True
    assert out["ok"] is None and out["none"] is None
    # SSE handleLine + JSON mot lan deu kiem payload loi trong 200.
    assert "providerStreamError(json)" in SRC


def test_retry_reuses_results_and_never_silent():
    body = SRC.split("function showAskError")[1].split("function renderPartial")[0]
    # Retry truyen hits da tra, khong tra cuu lai tu dau.
    assert "toolHits" in body
    # Bi chan cooldown/dang xu ly: thong bao aria-live, khong return im lang,
    # khong xoa bong loi truoc khi ask() nhan luot.
    assert "answerStatus" in body
    assert "Đang thử lại" in body
    assert body.index("ask(question") < body.index("bubble.remove()")
    ask = SRC.split("function ask(question, opts)")[1].split("function askLegacy")[0]
    assert "opts.toolHits" in ask
    assert "return true" in ask and "return false" in ask
    legacy = SRC.split("function askLegacy")[1].split("function appendInline")[0]
    assert "toolHits" in legacy
    assert "Dùng lại" in legacy
    # Ca model tra rong (tool + legacy) di qua showAskError de co nut
    # Thu lai + ghi chu ket qua da tra, khong text tran khong nut.
    assert SRC.count("kind: 'empty'") >= 2
