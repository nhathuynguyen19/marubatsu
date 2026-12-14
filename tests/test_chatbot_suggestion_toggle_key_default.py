"""Toggle suggestion + mac dinh luu key tren may (Chu tich 01:31 15/12/2026).

Exact-sequence: mac dinh bat; tat thi system prompt khong kem khoi
goi y (tiet kiem token ra), refreshSuggestions khong goi provider,
an suggestion hien tai; bat lai truy van lai. Dropdown Luu key mac
dinh luu ma hoa tren may; nguoi cu da chon phien giu nguyen.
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


def test_suggestions_default_on_and_only_explicit_false_turns_off():
    r = node("""({
      fresh: c.archSettings({}).suggestionsEnabled,
      legacy: c.archSettings({personalData:true}).suggestionsEnabled,
      nul: c.archSettings({suggestionsEnabled:null}).suggestionsEnabled,
      off: c.archSettings({suggestionsEnabled:false}).suggestionsEnabled,
      on: c.archSettings({suggestionsEnabled:true}).suggestionsEnabled
    })""")
    assert r == {"fresh": True, "legacy": True, "nul": True,
                 "off": False, "on": True}


def test_answer_request_drops_suggestion_block_when_off():
    r = node("""(() => {
      const base = {provider:'openrouter',
        baseUrl:'https://openrouter.ai/api/v1', model:'m', apiKey:'k'};
      const sys = (req) => JSON.parse(req.options.body).messages[0].content;
      return {
        archOn: sys(c.archProviderRequest(base, {messages:[]}, '映画?')),
        archOff: sys(c.archProviderRequest(
          {...base, suggestionsEnabled:false}, {messages:[]}, '映画?')),
        legacyOn: sys(c.providerRequest(base, '映画 nghĩa là gì', [], null, [])),
        legacyOff: sys(c.providerRequest(
          {...base, suggestionsEnabled:false}, '映画 nghĩa là gì', [], null, []))
      };
    })()""")
    assert "MARUBATSU_SUGGESTIONS" in r["archOn"]
    assert "MARUBATSU_SUGGESTIONS" in r["legacyOn"]
    # Tat: khong yeu cau model sinh khoi goi y -> khong ton token ra.
    assert "MARUBATSU_SUGGESTIONS" not in r["archOff"]
    assert "MARUBATSU_SUGGESTIONS" not in r["legacyOff"]
    # Phan system prompt chinh giu nguyen.
    assert r["archOff"] and r["archOn"].startswith(r["archOff"])


def test_toggle_ui_and_no_background_suggestion_requests_when_off():
    # Co toggle trong Cai dat, luu ben vung cung settings.
    assert "suggestionToggle" in SRC
    assert "suggestionsEnabled: els.suggestionToggle" in SRC
    # refreshSuggestions/showSessionSuggestions chan ngay khi tat,
    # truoc gate/key/fetch provider.
    refresh = SRC.split("function refreshSuggestions(reason) {", 1)[1]
    refresh = refresh.split("function showSessionSuggestions", 1)[0]
    assert "suggestionsEnabled()" in refresh
    assert refresh.index("suggestionsEnabled()") < refresh.index("fetch(")
    # Sau dap an: tat thi khong set pending, khong goi rieng lay goi y.
    assert "state.pendingSuggestions = []" in SRC
    # Render an han khi tat ke ca con suggestion cu/loading.
    render = SRC.split("function renderSuggestions() {", 1)[1]
    render = render.split("function setSuggestions", 1)[0]
    assert "suggestionsEnabled()" in render
    assert "els.suggestions.hidden = true" in render


def test_key_storage_defaults_to_device_but_keeps_explicit_session():
    # Nguoi moi/chua chon: mac dinh luu ma hoa tren may.
    assert "keyMode: 'encrypted'" in SRC
    assert "els.keyMode.value = s.keyMode || 'encrypted'" in SRC
    # Dropdown uu tien tren may truoc phien, nhan ro mac dinh.
    dropdown = SRC.split("var keyMode = field(gKey, 'Lưu key'", 1)[1][:400]
    assert dropdown.index("'encrypted'") < dropdown.index("'session'")
    assert "mặc định" in dropdown
    # Nguoi cu da chon phien: settings da luu keyMode='session'
    # van duoc ton trong (chi doi mac dinh khi chua co lua chon).
    assert "s.keyMode || 'encrypted'" in SRC
    assert "keyMode: els.keyMode.value" in SRC
