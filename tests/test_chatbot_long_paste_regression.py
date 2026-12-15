"""BUG chatbot dan van ban dai bi cat (Chu tich bao 15:15 15/12/2026).

Exact-sequence: dan doan dai >500 ky tu vao o chatbot -> giu nguyen
trong o nhap (khong maxlength cat im lang) -> gui -> payload provider
+ lich su phien chua du doan van, ke ca cuoi doan. Gioi han that
20.000 ky tu: vuot thi bao ro vuot bao nhieu, chan gui, khong cat
va khong mat phan da dan.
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


def test_long_paste_state_and_limit_reporting():
    r = node("""(() => {
      const para = ('学校で日本語を勉強します。'.repeat(120)) + 'ENDMARKER';
      return {
        max: c.CHAT_INPUT_MAX_CHARS,
        paraLen: [...para].length,
        para: c.chatInputState(para),
        near: c.chatInputState('a'.repeat(19990)),
        over: c.chatInputState('a'.repeat(20005)),
        empty: c.chatInputState('   ')
      };
    })()""")
    assert r["max"] == 20000
    assert r["paraLen"] > 500
    assert r["para"]["canSend"] is True and r["para"]["over"] == 0
    assert r["near"]["remaining"] == 10 and r["near"]["canSend"] is True
    assert r["over"]["canSend"] is False and r["over"]["over"] == 5
    assert "5" in r["over"]["message"]
    assert r["empty"]["canSend"] is False


def test_long_text_reaches_provider_payload_and_history_uncut():
    r = node("""(() => {
      const para = 'Dịch đoạn sau: ' + '今日はいい天気ですね。'.repeat(150)
        + 'ENDMARKER';
      const base = {provider:'openrouter',
        baseUrl:'https://openrouter.ai/api/v1', model:'m', apiKey:'k'};
      const arch = JSON.parse(c.archProviderRequest(
        base, {messages:[{role:'user', content:para}]}, para).options.body);
      const legacy = JSON.parse(c.providerRequest(
        base, para, [], null,
        [{role:'user', content:para}]).options.body);
      const sess = c.newSession();
      sess.messages.push({role:'user', content:para});
      return {
        len: [...para].length,
        archHasEnd: JSON.stringify(arch).includes('ENDMARKER'),
        archCount: JSON.stringify(arch).split('ENDMARKER').length - 1,
        legacyHasEnd: JSON.stringify(legacy).includes('ENDMARKER'),
        historyHasEnd: sess.messages[0].content.endsWith('ENDMARKER'),
        historyLen: [...sess.messages[0].content].length
      };
    })()""")
    assert r["len"] > 500
    assert r["archHasEnd"] and r["archCount"] == 2
    assert r["legacyHasEnd"]
    assert r["historyHasEnd"] and r["historyLen"] == r["len"]


def test_composer_never_silently_truncates_paste():
    # Khong con gioi han 500 o o nhap lan duong gui ask().
    assert "input.maxLength = 500" not in SRC
    assert "trim().slice(0, 500)" not in SRC
    assert "maxLength" not in SRC.split("mb-chat-input", 1)[1][:400]
    # Dem ky tu + canh bao vuot gioi han, aria-live, aria-invalid.
    assert "mb-composer-count" in SRC
    assert "chatInputState" in SRC
    assert "aria-live" in SRC.split("mb-composer-count", 1)[1][:600] or \
        "composerCount" in SRC
    # Vuot gioi han: chan gui truoc khi xoa o nhap (khong mat phan da dan).
    submit = SRC.split("form.addEventListener('submit'", 1)[1]
    assert submit.index("chatInputState") < submit.index("input.value = ''")
    # Autosize giu nguyen: cao toi da 120px roi cuon trong o.
    assert "Math.min(els.input.scrollHeight, 120)" in SRC
