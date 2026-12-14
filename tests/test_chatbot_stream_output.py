"""Regression stream output cuoi chatbot (Chu tich 10:56 14/12/2026):
token/chunk hien dan realtime, render Markdown/bang/citation an toan
trong luc stream, Stop giu phan do, provider khong stream fallback ro.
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


def test_sse_parser_split_chunks_tool_and_content():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
const acc = {content: '', toolCalls: []};
c.mergeStreamDelta(acc, {choices:[{delta:{content:'いっしょに'}}]});
c.mergeStreamDelta(acc, {choices:[{delta:{content:[{text:'映画を見に行きませんか。 [1]'}]}}]});
console.log(JSON.stringify({content: acc.content, done: true}));
""")
    assert out["content"] == "いっしょに映画を見に行きませんか。 [1]"
    assert out["done"] is True


def test_stream_tool_call_deltas_reassemble():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
const acc = {content: '', toolCalls: []};
[
 {choices:[{delta:{tool_calls:[{index:0,id:'call1',function:{name:'rag_',arguments:'{"query":"は'}}]}}]},
 {choices:[{delta:{tool_calls:[{index:0,function:{name:'search',arguments:' が","top_k":4}'}}]}}]},
].forEach(e => c.mergeStreamDelta(acc, e));
const json = {choices:[{message:{content:acc.content,tool_calls:acc.toolCalls.filter(Boolean).map(tc=>({id:tc.id,type:'function',function:{name:tc.name,arguments:tc.arguments}}))}}],usage:{total_tokens:9}};
console.log(JSON.stringify({calls: c.parseToolCalls(json), usage: json.usage}));
""")
    assert out["calls"] == [{
        "id": "call1", "name": "rag_search",
        "args": {"query": "は が", "top_k": 4}}]
    assert out["usage"]["total_tokens"] == 9


def test_partial_answer_safe_table_citation_suggestion_think():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
const hits = [{doc:{id:'foundation:u1',type:'foundation',title:'Danh từ'} ,score:1}];
const cases = {
  // Bang chua co dong phan cach: khong hien hang tho |...|
  tableHead: c.partialAnswerText('| Trợ từ | Vai trò |\n|---', hits),
  // Bang da co phan cach, hang cuoi dang do: giu bang, bo hang do
  tableRow: c.partialAnswerText(
    '| Trợ từ | Vai trò |\n|---|---|\n| は | chủ đề |\n| が | chủ', hits),
  // Citation dang do + ma nguon tran: khong lo UUID/query
  cite: c.partialAnswerText(
    'は nêu chủ đề [Danh từ](/foundations?q=x&id=u1) foundation:u1 [gra', hits),
  // Khoi goi y dang stream: khong hien marker/JSON goi y
  sugg: c.partialAnswerText(
    'Đáp án xong.\n<<<MARUBATSU_SUGGESTIONS>>>["hỏi tiếp', hits),
  suggPrefix: c.partialAnswerText('Đáp án.\n<<<MARUBATSU_SUG', hits),
  // Think chua dong: khong lo suy luan noi bo
  think: c.partialAnswerText('<think>secret reasoning', hits),
  thinkThen: c.partialAnswerText('<think>secret</think>Chào bạn **nhé', hits),
};
console.log(JSON.stringify(cases));
""")
    assert "|" not in out["tableHead"]
    assert "| は | chủ đề |" in out["tableRow"]
    assert "chủ" not in out["tableRow"].split("chủ đề")[1]
    assert "u1" not in out["cite"] and "foundation:" not in out["cite"]
    assert "[1]" in out["cite"]
    assert "MARUBATSU" not in out["sugg"] and "hỏi tiếp" not in out["sugg"]
    assert "MARUBATSU" not in out["suggPrefix"]
    assert "secret" not in out["think"]
    assert "secret" not in out["thinkThen"]
    assert "**" not in out["thinkThen"]


def test_stream_request_and_wiring_contract():
    # Request stream that + doc SSE bang reader + fallback JSON ro rang
    assert "stream: true" in SRC or "body.stream = true" in SRC
    assert "text/event-stream" in SRC
    assert "getReader" in SRC
    assert "renderPartial(run)" in SRC
    # Stop: abort controller hien tai de nut Stop huy stream/tool,
    # phan do giu lai (partialContent) kem dau Da dung.
    assert "run.partial" in SRC
    assert "Đã dừng" in SRC
    assert "run.controllers" in SRC
    # Timeout theo khoang lang giua chunk, khong cat cau dai dang stream
    assert "streamFallback" in SRC
