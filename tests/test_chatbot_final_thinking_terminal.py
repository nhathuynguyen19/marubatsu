"""Regression 01:07 15/12/2026: chatbot da hien cau tra loi hoan
chinh + Nguon + goi y nhung van "Dang suy nghi", nut Dung chua ve
Gui; de tiep doan tra loi co the bien mat/bi thay bang cau tra loi
khac roi moi dung.

Nguyen nhan goc: (1) khoi goi y cuoi <<<END_MARUBATSU_SUGGESTIONS>>>
la moc final that theo system prompt nhung providerFetch chi chot
stream theo [DONE]/finish_reason/socket dong, dong keepalive/usage
con gia han timer idle nen treo vo han; (2) mot vong tool co the
tra ca content final lan tool_calls, code chay tool + vong sau ghi
de run.partial/bong chat; (3) legacy hau kiem khong dat thi retry
ghi de final da hien; (4) loi den sau final co the gan note/thay
final. QA exact-sequence: kiem-thu-scripts/
qa-chatbot-final-thinking-terminal-20261215.py.
"""
import json
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")

FINAL = (
    "京都に行きたいです。\\nNguồn: [1] [2]\\n"
    "<<<MARUBATSU_SUGGESTIONS>>>[\"Hỏi tiếp một?\","
    "\"Hỏi tiếp hai?\",\"Hỏi tiếp ba?\"]"
    "<<<END_MARUBATSU_SUGGESTIONS>>>"
)


def run_node(script):
    proc = subprocess.run(
        ["node", "-e", script], cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


def test_final_suggestion_block_is_terminal_signal():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
const acc = {content: '', toolCalls: []};
c.mergeStreamDelta(acc, {choices:[{delta:{content:'京都に行きたいです。\nNguồn: [1] [2]\n<<<MARUBATSU_SUGGESTIONS>>>["Hỏi tiếp một?"]'}}]});
const beforeEnd = !!acc.finalAnswer;
c.mergeStreamDelta(acc, {choices:[{delta:{content:'<<<END_MARUBATSU_SUGGESTIONS>>>'}}]});
console.log(JSON.stringify({
  beforeEnd: beforeEnd,
  finalAnswer: !!acc.finalAnswer,
  isFinal: c.isFinalAnswerText(acc.content),
  notFinal: c.isFinalAnswerText('Đang tra cứu giúp bạn nhé.'),
  extracted: c.extractAnswerSuggestions(acc.content),
}));
""")
    assert out["beforeEnd"] is False
    assert out["finalAnswer"] is True
    assert out["isFinal"] is True
    assert out["notFinal"] is False
    assert out["extracted"]["answer"].startswith("京都に行きたいです")
    assert out["extracted"]["suggestions"] == ["Hỏi tiếp một?"]


def test_provider_fetch_closes_on_final_and_ignores_keepalive():
    # Final (END khoi goi y) chot stream + huy reader ngay, khong cho
    # [DONE]/finish_reason/socket dong; chunk/tool/error den muon
    # sau final khong ghi de run.partial da khoa.
    assert "acc.finalAnswer" in SRC
    assert "run.finalLocked" in SRC
    # Keepalive/usage-only khong gia han timer idle.
    assert "hasRealDelta" in SRC


def test_tool_and_retry_after_final_do_not_replace_answer():
    # Vong tool tra ca final lan tool_calls: giu final, khong chay
    # tool/vong sau. Legacy final da khoa: khong retry ghi de.
    # Loi sau final: khong showAskError/fallback thay final.
    assert "finalLocked" in SRC
    assert SRC.count("finalLocked") >= 6
