"""Hotfix 14/12/2026: chatbot khong an/template cau tra loi model.

Exact-sequence Chu tich live-test FAIL: hello bi an; moi xem phim /
the nai / chao tieng Nhat tra template "chua ghep duoc". Nguyen nhan:
duong tool tra rong (content dang mang / het vong tool) thi thay
template; duong legacy hau kiem hai lan khong dat thi an.
"""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "frontend/assets/chatbot.js"


def node(expr):
    out = subprocess.run(
        ["node", "-e", f"const c=require({json.dumps(str(JS))});"
         f"console.log(JSON.stringify({expr}))"],
        capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_parse_provider_content_array_and_text():
    r = node("""({
      array: c.parseProviderResponse({choices:[{message:{content:[
        {type:'text',text:'こんにちは。'},{type:'text',text:' Chào bạn!'}]}}]}),
      text: c.parseProviderResponse({choices:[{text:'おめでとう！'}]}),
      empty: c.parseProviderResponse({choices:[{message:{content:''}}]})
    })""")
    assert r["array"] == "こんにちは。 Chào bạn!"
    assert r["text"] == "おめでとう！"
    assert r["empty"] is None


def test_usable_model_answer_never_hidden_template():
    r = node("""({
      hello: c.usableModelAnswer('Hello! Chào bạn, hôm nay học gì nào?'),
      invite: c.usableModelAnswer('いっしょに映画を見に行きませんか。'),
      nai: c.usableModelAnswer('Kiến thức ngoài Marugoto: thể ない: 行く → 行かない。'),
      refusal: c.usableModelAnswer('Mình chưa tìm thấy nội dung này trong Marubatsu.'),
      hidden: c.usableModelAnswer('Câu trả lời của model không khớp dữ liệu Marubatsu nên mình đã ẩn.'),
      tpl: c.usableModelAnswer('Kiến thức ngoài Marugoto: mình chưa ghép được câu trả lời từ dữ liệu trên máy, thử hỏi lại ngắn hơn nhé.'),
      empty: c.usableModelAnswer('')
    })""")
    assert r["hello"] and r["invite"] and r["nai"]
    assert r["refusal"] is None and r["hidden"] is None
    assert r["tpl"] is None and r["empty"] is None


def test_no_hide_or_template_in_ask_paths():
    src = JS.read_text(encoding="utf-8")
    ask = src[src.index("function askWithTools"):]
    # Chi con chuoi guard trong usableModelAnswer (truoc askWithTools)
    # va chi dan ep model khong noi cau do.
    assert "nên mình đã ẩn" not in ask
    assert "thử hỏi lại ngắn hơn nhé" not in ask
    assert "finalFallbackAnswer(hits, question, index, answer)" not in ask
    assert "forcedFinal" in ask
    assert "noTools: true" in ask
    assert "usableModelAnswer(answer) || usableModelAnswer(firstAnswer)" in ask


def test_forced_final_request_has_no_tools():
    r = node("""(() => {
      const req = c.archProviderRequest(
        {baseUrl:'https://provider.test/v1', model:'m', apiKey:'k',
         supportsTools:false},
        {messages:[], summary:''}, null,
        {extraMessages:[{role:'user',content:'cách chia thể nai'}],
         noTools:true});
      const body = JSON.parse(req.options.body);
      return {tools: body.tools || null, max: body.max_tokens || null,
              temp: body.temperature ?? null};
    })()""")
    assert r["tools"] is None
    # Mac dinh nha cung cap: khong gui max_tokens/temperature.
    assert r["max"] is None and r["temp"] is None
