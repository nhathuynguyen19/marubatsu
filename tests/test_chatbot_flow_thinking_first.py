"""Regression 21:50-21:51 15/12/2026: khi moi hoi chatbot phai
thinking ngay; model tra tool call roi he thong moi xu ly tool.

Flow chuan (Chu tich 20:45 + tham khao nguyen tac OpenCode):
system + tools + history -> goi model ngay -> output hoac tool call
-> thuc thi tool -> tool result + history gui lai model -> lap toi
final khong con tool. He thong khong tu tra cuu truoc khi model ra
lenh o duong tool; greeting/out_of_scope khong bi classify chan
khoi duong tool; chi muc/personal docs chi can khi tool call den.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def _body(start, end):
    return SRC.split(start)[1].split(end)[0]


def test_thinking_panel_created_synchronously_before_prompt_and_key_gate():
    ask = _body("function ask(question, opts)", "function askLegacy")
    # Panel thinking phai hien ngay khi gui, truoc loadActivePrompt/
    # gateForAsk (mang + doc key), khong doi toi askWithTools.
    assert "startThinkingPanel(run)" in ask
    # 09:12 16/12: xac minh quyen server (verifyChatAccess ->
    # loadActivePrompt kem token) truoc provider; thinking panel
    # van tao dong bo truoc buoc mang do.
    assert ask.index("startThinkingPanel(run)") < ask.index("verifyChatAccess()")
    assert ask.index("startThinkingPanel(run)") < ask.index("gateForAsk()")
    helper = _body("function startThinkingPanel(run)", "function finishThinkingPanel")
    assert "Đang suy nghĩ · 0s…" in helper
    assert "run.details" in helper and "run.summary" in helper
    assert "run.toolList" in helper and "run.thinking" in helper


def test_model_decides_tools_no_classify_bypass_no_preload_block():
    tools = _body("function askWithTools(question, run)", "function ask(question, opts)")
    # Greeting/out_of_scope van gui system+tools+history cho model
    # quyet dinh; classify khong chan khoi duong tool.
    assert "classifyQuestion(question).category" not in tools.split(
        "function round")[0]
    # Chi muc/personal docs khong chan request model dau tien: chi
    # await khi model da tra tool call can thuc thi.
    assert "Promise.all([ensureIndex(), loadPersonalDocs(), currentKey()])" not in tools
    assert "toolDataPromise" in tools
    execute = tools.split("function executeCalls")[1].split("function absorbCited")[0]
    assert "toolDataPromise.then" in execute
    # Tool chi chay tu calls model tra ve, ket qua gui lai vong sau.
    assert "executeCalls(calls, msg)" in tools
    assert "role: 'tool'" in tools


def test_legacy_fallback_labelled_as_system_not_model_tool_call():
    legacy = _body("function askLegacy(question, run, opts)", "function appendInline")
    # Duong du phong model khong ho tro tool: ghi ro he thong tra
    # cuu du phong, khong lam nguoi dung tuong AI ra lenh goi tool.
    assert "hệ thống tra cứu dự phòng" in legacy
    assert "Model không hỗ trợ tool call" in legacy
