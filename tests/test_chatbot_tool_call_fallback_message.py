"""Regression BUG chatbot bao sai model khong dung duoc tool call
(Chu tich bao 00:10 16/12/2026): model meta/muse-ember-1.1:free
tren OpenRouter goi tool that duoc (kiem chung qua connector:
round tool_calls -> tool result -> final), nhung client coi MOI
400/404/422 la "model khong ho tro tool call", roi ve RAG du phong
kem ghi chu bao sai va luu supportsTools=false vinh vien. Vi du
that: thieu hau to :free -> OpenRouter 404 "No endpoints found
for meta/muse-ember-1.1." (loi ten model, khong phai tool).
Yeu cau: chi fallback legacy khi thong diep loi cua provider noi
ro tool/function khong duoc ho tro; loi khac hien dung thong diep
provider, khong luu supportsTools=false.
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


def test_exact_sequence_openrouter_errors_not_mislabeled_as_no_tools():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
console.log(JSON.stringify({
  modelNotFound: c.shouldFallbackToLegacy({status: 404, provider: true,
    message: 'No endpoints found for meta/muse-ember-1.1.'}),
  badParam: c.shouldFallbackToLegacy({status: 400, provider: true,
    message: 'Invalid value for max_tokens: must be positive'}),
  toolsUnsupported: c.shouldFallbackToLegacy({status: 400, provider: true,
    message: 'tools are not supported by this model'}),
  functionUnsupported: c.shouldFallbackToLegacy({status: 422, provider: true,
    message: 'Function calling is not supported for this endpoint'}),
  noToolsEndpoint: c.shouldFallbackToLegacy({status: 404, provider: true,
    message: 'No endpoints found that support tool use'}),
  bare400: c.shouldFallbackToLegacy({status: 400, provider: true}),
  rate: c.shouldFallbackToLegacy({status: 429, provider: true,
    message: 'tools are not supported by this model'}),
}));
""")
    # Loi ten model / tham so: khong duoc bao "model khong ho tro tool".
    assert out["modelNotFound"] is False
    assert out["badParam"] is False
    # Provider noi ro tool/function khong ho tro: moi ve RAG du phong.
    assert out["toolsUnsupported"] is True
    assert out["functionUnsupported"] is True
    assert out["noToolsEndpoint"] is True
    # Khong co thong diep (provider tra rong): giu hanh vi cu.
    assert out["bare400"] is True
    # 429 khong bao gio fallback du thong diep chua chu tool.
    assert out["rate"] is False


def test_provider_error_message_shows_real_provider_reason():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
const info = c.providerErrorInfo(404, null, 0,
  {message: 'No endpoints found for meta/muse-ember-1.1.'});
console.log(JSON.stringify({info, msg: c.providerErrorMessage(info)}));
""")
    assert out["info"]["kind"] == "bad-request"
    assert "No endpoints found" in out["msg"]
    assert "404" in out["msg"]


def test_provider_fetch_captures_error_body_message():
    # providerFetch phai doc error.message tu body loi de phan loai,
    # khong nem loi chi co status roi doan "khong ho tro tool".
    body = SRC.split("function providerFetch")[1].split(
        "function syncMinimal")[0]
    assert "err.message" in body or "j.error" in body
    assert "message:" in body
    # supportsTools=false chi luu tren duong fallback da phan loai.
    assert SRC.count("supportsTools: false") >= 1
    ask_tools = SRC.split("function askWithTools")[1].split(
        "function ask(")[0]
    assert "shouldFallbackToLegacy(err)" in ask_tools
