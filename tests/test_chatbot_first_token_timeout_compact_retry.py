"""Regression BUG chatbot 16:09 15/12/2026 (Chu tich kiem live).

Exact-sequence: cau goc on ngu phap A2-3 lesson 1-10 tra 7 ket qua,
luot dau va Thu lai deu "Nha cung cap loi" 31s (qua 30 giay chua co
du lieu moi). Ban #899/#900 da dung so ket qua + retry dung lai hits
nhung retry gui nguyen payload nen lap lai timeout.

Yeu cau: first-token cho lau hon co tien trien/Stop, context/history
nen co tran, timeout thi tu thu lai gon mot lan (it hits hon, context
ngan hon, gioi han output, chi dan tra loi gon), van timeout thi hien
dan y tu ket qua da tra + nut thu gon hon, khong vong lap 31s.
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


def test_first_token_timeout_longer_than_idle_with_progress():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
console.log(JSON.stringify({
  first: c.PROVIDER_FIRST_TOKEN_TIMEOUT_MS,
  idle: c.PROVIDER_IDLE_TIMEOUT_MS,
  plan0: c.providerTimeoutPlan({}),
  planCompact: c.providerTimeoutPlan({compactLevel: 1}),
  wait20: c.providerWaitMessage(20000, false),
  wait45: c.providerWaitMessage(45000, false),
  waitData: c.providerWaitMessage(45000, true),
}));
""")
    # Model cham first-token >30s (ca Chu tich) khong bi cat o 30s nua;
    # sau khi co du lieu that, idle van co tran de khong treo vo han.
    assert out["first"] >= 75000
    assert 20000 <= out["idle"] <= 45000
    assert out["plan0"]["firstTokenMs"] >= 75000
    assert out["planCompact"]["firstTokenMs"] >= 60000
    assert "Đang chờ model" in out["wait20"]
    assert "Dừng" in out["wait45"]
    assert out["waitData"] == ""
    body = SRC.split("function providerFetch")[1].split("function syncMinimal")[0]
    # Timer phan biet chua co du lieu that / da co du lieu; reasoning
    # delta tinh la tien trien, khong bi coi la im lang.
    assert "firstToken" in body or "firstData" in body
    assert "reasoning" in body
    assert "providerWaitMessage" in SRC


def test_context_and_history_are_compacted_with_budget():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
const hits = Array.from({length: 7}, (_, i) => ({doc: {
  id: 'g' + i, type: 'grammar', title: 'Mẫu ' + i,
  body: ('Nội dung mẫu ' + i + ' 例文です。 ').repeat(80),
  short: 'Mẫu ' + i + ' nghĩa ngắn', cite: 'Ngữ pháp mẫu ' + i,
  href: '/grammar#g' + i}, score: 1}));
const full = c.contextText(hits);
const compact = c.compactContextText(hits, 1);
const compact2 = c.compactContextText(hits, 2);
const history = Array.from({length: 20}, (_, i) => ({
  role: i % 2 ? 'assistant' : 'user', content: 'x'.repeat(2000) + i}));
const req = JSON.parse(c.archProviderRequest(
  {baseUrl: 'https://provider.test/v1', model: 'm', apiKey: 'k'},
  {summary: '', messages: history}, 'ôn ngữ pháp a2-3 lesson 1-10')
  .options.body);
const legacy = JSON.parse(c.providerRequest(
  {baseUrl: 'https://provider.test/v1', model: 'm', apiKey: 'k',
   suggestionsEnabled: true},
  'ôn ngữ pháp a2-3 lesson 1-10', hits, null, history,
  {compactLevel: 1}).options.body);
console.log(JSON.stringify({
  fullLen: full.length, compactLen: compact.length,
  compact2Len: compact2.length,
  compactHasFirst: compact.includes('[1]'),
  archBodyLen: JSON.stringify(req).length,
  legacyBodyLen: JSON.stringify(legacy).length,
  legacyMaxTokens: legacy.max_tokens || null,
  legacyUser: legacy.messages[legacy.messages.length - 1].content,
}));
""")
    assert out["compactLen"] < out["fullLen"] * 0.65
    assert out["compact2Len"] < out["compactLen"]
    assert out["compactHasFirst"]
    # History 20 x 2000 ky tu khong duoc gui nguyen ~49k nhu truoc.
    assert out["archBodyLen"] < 30000
    assert out["legacyBodyLen"] < 16000
    assert out["legacyMaxTokens"] and out["legacyMaxTokens"] <= 1200
    assert "gọn" in out["legacyUser"]


def test_timeout_auto_compact_retry_then_structured_fallback():
    out = run_node(r"""
const c = require('./frontend/assets/chatbot.js');
const hits = Array.from({length: 7}, (_, i) => ({doc: {
  id: 'g' + i, type: 'grammar', title: 'Mẫu ' + (i + 1),
  body: 'Mẫu ' + (i + 1) + ' — nghĩa ' + (i + 1) + '. Ví dụ: 例文です。',
  short: 'Mẫu ' + (i + 1) + ' nghĩa', cite: 'Ngữ pháp mẫu ' + (i + 1),
  href: '/grammar#g' + i}, score: 1}));
console.log(JSON.stringify({
  plan: c.compactRetryPlan(0, hits.length),
  plan2: c.compactRetryPlan(1, hits.length),
  fallback: c.timeoutFallbackAnswer(hits,
    'tôi muốn ôn ngữ pháp a2-3 từ lesson 1 đến lesson 10 dễ hiểu nhất'),
}));
""")
    assert out["plan"]["compactLevel"] == 1
    assert out["plan"]["hitLimit"] <= 4
    assert out["plan"]["maxTokens"] <= 1200
    assert out["plan2"]["compactLevel"] == 2
    assert out["plan2"]["hitLimit"] <= 3
    fb = out["fallback"]
    assert "Mẫu 1" in fb and "Mẫu 7" in fb
    assert "nhà cung cấp" in fb.lower()
    # Legacy timeout: tu thu lai gon mot lan truoc khi bao loi; loi
    # cuoi van co dan y + nut Thu lai gon hon, khong lap nguyen payload.
    legacy = SRC.split("function askLegacy")[1].split("function appendInline")[0]
    assert "compact" in legacy.lower()
    assert "timeoutFallbackAnswer" in SRC
    body = SRC.split("function showAskError")[1].split("function renderPartial")[0]
    assert "compactLevel" in body
