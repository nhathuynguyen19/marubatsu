"""Regression 22:29 15/12/2026: drop Suy nghi chua luong stream
thinking that tu API (reasoning_content/reasoning/reasoning_details),
khong ghi "Da dung N cong cu" trong Suy nghi; tool drop rieng.
Provider khong tra reasoning thi ghi gioi han trung thuc, khong bia.
"""
import json
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def _core(js):
    script = (
        "const fs=require('fs');const src=fs.readFileSync("
        + json.dumps(str(ROOT / "frontend/assets/chatbot.js"))
        + ",'utf8');const core=src.split('/* ===== UI =====')[0];"
        "eval(core.replace('var core =','globalThis.core ='));"
        "const c=globalThis.core;" + js
    )
    out = subprocess.run(["node", "-e", script], capture_output=True,
                         text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_reasoning_delta_fields_merge_without_double_count():
    out = _core("""
const acc={content:'',toolCalls:[]};
c.mergeStreamDelta(acc,{choices:[{delta:{reasoning_content:'Nghi '}}]});
c.mergeStreamDelta(acc,{choices:[{delta:{reasoning:'tiep ',
  reasoning_details:[{type:'reasoning.text',text:'tiep '}]}}]});
c.mergeStreamDelta(acc,{choices:[{delta:{reasoning_details:[
  {type:'reasoning.summary',summary:'tom tat '},
  {type:'reasoning.encrypted',data:'SECRET'},
  {type:'reasoning.text',text:'[REDACTED]'}]}}]});
c.mergeStreamDelta(acc,{choices:[{delta:{content:'<think>inline</think>Dap an'}}]});
console.log(JSON.stringify({reasoning:acc.reasoning||'',
  think:c.thinkText(acc.content),
  parsed:c.parseThinking({choices:[{message:{
    reasoning_details:[{type:'reasoning.text',text:'non-stream'}]}}]})}));
""")
    assert out["reasoning"] == "Nghi tiep tom tat "
    assert "SECRET" not in out["reasoning"]
    assert "REDACTED" not in out["reasoning"]
    assert out["think"] == "inline"
    assert out["parsed"] == "non-stream"


def test_thinking_summary_has_no_tool_count_and_tool_drop_separate():
    # Summary Suy nghi khong con "Da dung N cong cu" (tool drop rieng).
    assert "' · Đã dùng ' + nTools + ' công cụ'" not in SRC
    assert "' · Đã dùng ' + (nTools || 0) + ' công cụ'" not in SRC
    assert "mb-side-drop mb-tool-drop" in SRC
    assert "appendToolDrop(run" in SRC


def test_reasoning_stream_wired_into_thinking_drop_honest_limit():
    assert "function appendReasoningText(run" in SRC
    assert "mb-reasoning-text" in SRC
    fetch = SRC.split("function providerFetch(run")[1].split(
        "function askWithTools")[0]
    assert "appendReasoningText(run" in fetch
    # Provider khong tra reasoning: ghi gioi han, khong bia thinking.
    assert "không trả luồng suy nghĩ" in SRC
    assert "run.hasReasoning" in SRC


def test_reasoning_drop_has_no_provider_label_only_real_reasoning():
    """Chu tich 08:26 16/12: bo nhan Luong suy nghi tu nha cung
    cap khoi drop Suy nghi, chi hien reasoning that; provider
    khong tra reasoning van ghi gioi han trung thuc."""
    assert "Luồng suy nghĩ từ nhà cung cấp:" not in SRC
    append = SRC.split("function appendReasoningText(run")[1].split(
        "function wireSideDropA11y")[0]
    assert "run.reasoningEl.textContent = shown" in append
    assert "run.thinkingNote.hidden = true" in append
    finish = SRC.split("run.finishThinking = function")[1].split(
        "function finishThinkingPanel")[0]
    assert "run.thinkingNote.hidden = true" in finish
    assert "không trả luồng suy nghĩ" in finish
