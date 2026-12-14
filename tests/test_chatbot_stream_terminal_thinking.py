"""Bo sung regression 18:14 14/12/2026 (sau #654 chot [DONE]):
provider co the gui finish_reason ma khong gui [DONE] va giu ket
noi keep-alive; stream phai chot ngay theo finish_reason de nut
Dung ve nut Gui, khong request ngam. QA exact-sequence keep-alive
ca [DONE] lan finish_reason: kiem-thu-scripts/
qa-chatbot-stream-terminal-thinking-20261214.py (PASS 9/9 ba co
sang/toi+Minimal, gom tool/legacy/503/reload).
"""
import json
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def test_merge_stream_delta_records_finish_reason():
    proc = subprocess.run(["node", "-e", r"""
const c = require('./frontend/assets/chatbot.js');
const acc = {content: '', toolCalls: []};
c.mergeStreamDelta(acc, {choices:[{delta:{content:'Chào '}}]});
c.mergeStreamDelta(acc, {choices:[{delta:{content:'bạn'}, finish_reason:'stop'}]});
const acc2 = {content: '', toolCalls: []};
c.mergeStreamDelta(acc2, {choices:[{delta:{tool_calls:[{index:0,id:'call1',
  function:{name:'rag_search',arguments:'{"query":"は が"}'}}]},
  finish_reason:'tool_calls'}]});
console.log(JSON.stringify({content: acc.content,
  finish: acc.finishReason, finish2: acc2.finishReason}));
"""], cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    assert out == {"content": "Chào bạn", "finish": "stop",
                   "finish2": "tool_calls"}


def test_finish_reason_terminates_stream_without_done():
    assert "if (acc.finishReason) streamDone = true;" in SRC
    assert "reader.cancel()" in SRC
