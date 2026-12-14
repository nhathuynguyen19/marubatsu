"""Stop chatbot 14/12/2026 (Chu tich chot 10:52): giu phan da tra loi do.

Dang tra loi nut gui chuyen Stop; bam Stop huy stream/tool dang do
ngay; cau hoi + phan tra loi do giu trong lich su local kem dau
"Da dung", context luot sau gom cau hoi + phan do de noi "tiep tuc";
tool da xong giu ket qua/ma nguon, tool do huy khong dua ket qua
nua voi; Stop truoc khi co chu chi hien "Da dung", khong tao
assistant rong trong context; mo lai phien giu nguyen.
"""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "frontend/assets/chatbot.js"
SRC = JS.read_text(encoding="utf-8")


def node(expr):
    out = subprocess.run(
        ["node", "-e", f"const c=require({json.dumps(str(JS))});"
         f"console.log(JSON.stringify({expr}))"],
        capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_stream_delta_content_and_tool_calls():
    r = node("""(() => {
      const acc = {content:'', toolCalls:[]};
      c.mergeStreamDelta(acc, {choices:[{delta:{content:'いっしょに'}}]});
      c.mergeStreamDelta(acc, {choices:[{delta:{content:'映画を'}}]});
      c.mergeStreamDelta(acc, {choices:[{delta:{tool_calls:[
        {index:0,id:'call1',function:{name:'rag_search',arguments:'{"que'}}]}}]});
      c.mergeStreamDelta(acc, {choices:[{delta:{tool_calls:[
        {index:0,function:{arguments:'ry":"映画"}'}}]}}]});
      return acc;
    })()""")
    assert r["content"] == "いっしょに映画を"
    assert r["toolCalls"][0]["name"] == "rag_search"
    assert r["toolCalls"][0]["arguments"] == '{"query":"映画"}'
    assert r["toolCalls"][0]["id"] == "call1"


def test_visible_partial_hides_think_and_suggestion_block():
    r = node("""({
      a: c.visiblePartialText('<think>internal</think>こんにちは。<<<MARUBATSU_SUGGESTIONS>>>["x?"]'),
      b: c.visiblePartialText('Đang trả lời dở<<<MARUBAT'),
      c: c.visiblePartialText('')
    })""")
    assert r["a"] == "こんにちは。"
    assert "MARUBAT" not in r["b"] and "Đang trả lời dở" in r["b"]
    assert r["c"] == ""


def test_stopped_turn_context_keeps_question_and_partial():
    r = node("""(() => {
      const session = {summary:'', messages:[
        {role:'user', content:'Cách mời đi xem phim?'},
        {role:'assistant', content:'いっしょに映画を', stopped:true}]};
      const req = c.archProviderRequest(
        {baseUrl:'https://provider.test/v1', model:'m', apiKey:'k',
         supportsTools:false}, session, 'tiếp tục', {noTools:true});
      return JSON.parse(req.options.body).messages;
    })()""")
    joined = "\n".join(m["content"] for m in r)
    assert "Cách mời đi xem phim?" in joined
    assert "いっしょに映画を" in joined
    assert "đã dừng" in joined.lower()
    assert r[-1]["content"] == "tiếp tục"


def test_legacy_request_includes_stopped_history():
    r = node("""(() => {
      const req = c.providerRequest(
        {baseUrl:'https://provider.test/v1', model:'m', apiKey:'k'},
        'tiếp tục', [], null,
        [{role:'user', content:'Cách mời đi xem phim?'},
         {role:'assistant', content:'いっしょに映画を', stopped:true}]);
      return JSON.parse(req.options.body).messages;
    })()""")
    joined = "\n".join(m["content"] for m in r)
    assert "Cách mời đi xem phim?" in joined
    assert "いっしょに映画を" in joined


def test_stop_ui_contract_in_source():
    # Nut gui chuyen Stop khi dang xu ly, bam la huy ngay.
    assert "mb-stop" in SRC
    assert "'Dừng'" in SRC or '"Dừng"' in SRC
    assert "stopAsk" in SRC
    assert "Đã dừng" in SRC
    # Stream that tu provider, khong chi doi JSON mot cuc.
    assert "stream: true" in SRC or "body.stream = true" in SRC
    assert "getReader" in SRC
    # Phan do + dau dung luu trong phien local, mo lai van hien.
    assert "stopped: true" in SRC
