"""Regression 20:37 15/12/2026: chatbot suy nghi hon 30s va sau khi
tra loi lai tiep tuc suy nghi (Chu tich bao hoi quy).

Exact-sequence provider gia (QA script
kiem-thu-scripts/qa-chatbot-thinking-regression-20261215.py):
1) reasoning delta >30s truoc content -> final END + finish_reason,
   chunk muon bi bo, thinking dung.
2) content dap an da hien roi reasoning delta keo dai: truoc sua
   #901 cho reasoning reset idle 30s moi delta nen sau dap an 12s
   van "Dang suy nghi - 14s", processing/Stop/mascot working toi
   khi provider dong/tran tong 180s.
3) final usable thieu END goi y nhung finish_reason=stop: truoc sua
   legacy hau kiem foreign-japanese goi vong sua thu 6 ghi de dap
   an da hien; tool round tuong tu co the chay vong sau.
Yeu cau: mot moc terminal duy nhat cho final usable; reasoning sau
dap an that khong gia han thinking vo han; summary/Stop/mascot
chot cung final; dap an/tool results khong mat, khong retry lap.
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


def test_reasoning_after_substantial_answer_does_not_extend_thinking():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
const preamble = 'Mình tra cứu giúp bạn nhé.';
const answer = 'Đáp án đã hiện hoàn chỉnh: ôn mẫu 1 trước, sau đó mẫu 2 ' +
  'và mẫu 3 theo đúng thứ tự bài học [1]. Phần này đủ dài để là ' +
  'câu trả lời thật, không phải lời mở đầu tra cứu.';
const acc = {content: '', toolCalls: []};
c.mergeStreamDelta(acc, {choices: [{delta: {content: answer}}]});
const beforeReasoning = {
  substantial: c.isSubstantialAnswerText(acc.content),
  postAnswerReasoning: !!acc.postAnswerReasoning,
};
c.mergeStreamDelta(acc, {choices: [{delta: {reasoning_content: 'nghĩ tiếp'}}]});
console.log(JSON.stringify({
  preambleSubstantial: c.isSubstantialAnswerText(preamble),
  answerSubstantial: c.isSubstantialAnswerText(answer),
  beforeReasoning: beforeReasoning,
  postAnswerReasoning: !!acc.postAnswerReasoning,
  postAnswerIdleMs: c.PROVIDER_POST_ANSWER_IDLE_MS,
  plan: c.providerTimeoutPlan({}),
}));
""")
    assert out["preambleSubstantial"] is False
    assert out["answerSubstantial"] is True
    assert out["beforeReasoning"]["substantial"] is True
    assert out["beforeReasoning"]["postAnswerReasoning"] is False
    assert out["postAnswerReasoning"] is True
    # Reasoning sau dap an khong reset idle: tran 30s tinh tu content/tool cuoi.
    assert out["postAnswerIdleMs"] == 30000
    assert out["plan"]["postAnswerIdleMs"] == out["postAnswerIdleMs"]
    body = SRC.split("function providerFetch")[1].split("function syncMinimal")[0]
    assert "postAnswer" in body
    # Reasoning truoc content van la tien trien (first-token >30s
    # khong bi cat), chi reasoning SAU dap an moi khong gia han.
    assert "reasoning" in body and "firstToken" in body


def test_terminal_usable_answer_locked_without_suggestion_end():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
const answer = 'Đáp án giữ nguyên dù thiếu khối gợi ý: 京都に行きたいです。 ' +
  'Nghĩa là tôi muốn đi Kyoto, ôn theo mẫu đã tra [1]. ' +
  'Không gọi thêm vòng sửa để ghi đè câu trả lời đã hiện hoàn chỉnh này.';
const run = {};
const locked = c.lockTerminalAnswer(run, answer, 'stop');
const run2 = {};
const lockedNoFinish = c.lockTerminalAnswer(run2, answer, null);
const run3 = {};
const lockedPreamble = c.lockTerminalAnswer(run3, 'Mình tra cứu nhé.', 'tool_calls');
console.log(JSON.stringify({
  locked: locked, finalLocked: !!run.finalLocked,
  finalPartial: run.finalPartial || '',
  lockedNoFinish: lockedNoFinish,
  lockedPreamble: lockedPreamble,
}));
""")
    assert out["locked"] is True
    assert out["finalLocked"] is True
    assert "Đáp án giữ nguyên" in out["finalPartial"]
    # Chua co moc terminal thi khong khoa som (stream con viet tiep).
    assert out["lockedNoFinish"] is False
    # Loi mo dau ngan + tool_calls van duoc chay tool/vong sau.
    assert out["lockedPreamble"] is False
    # Flow Chinh 20:45: con tool call thi chua phai final, ke ca
    # content trung gian da dai; phai thuc thi tool + gui lai model.
    assert "isSubstantialAnswerText(rawFirst)" not in SRC.split(
        "function askWithTools")[1].split("function ask(")[0].split(
        "if (calls.length && n < a.toolRounds)")[0]
    # Legacy/tool dung chung khoa final: hau kiem/tool muon khong
    # goi vong sau ghi de dap an da khoa.
    assert SRC.count("lockTerminalAnswer") >= 3
    legacy = SRC.split("function askLegacy")[1].split("function appendInline")[0]
    assert "finalLocked" in legacy
    # Tool result kem lich su gui lai model: assistant tool_call
    # phai co role assistant, khong role null tu stream.
    assert "role: 'assistant'" in SRC


def test_thinking_panel_finishes_with_final_state():
    # Summary timer phai co mot duong chot dung chung cho final/loi/
    # dung, khong de interval cu ghi de "Da suy nghi" thanh
    # "Dang suy nghi" sau khi dap an da hien.
    assert "finishThinkingPanel" in SRC
    assert SRC.count("finishThinkingPanel") >= 4
    body = SRC.split("function showAskError")[1].split("function renderPartial")[0]
    assert "finishThinkingPanel" in body or "run.finishThinking" in body
    # Goi y tai ngam sau dap an khong thay chip bang "Dang tao..."
    # lam nguoi dung tuong chatbot van dang suy nghi.
    render = SRC.split("function renderSuggestions")[1].split(
        "function setSuggestions")[0]
    assert "suggestionLoading && !items.length" in render
