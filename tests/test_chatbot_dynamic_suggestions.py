"""Goi y dong chatbot (Chu tich duyet 09:57 14/12/2026).

Exact-sequence: phien moi 3 cau; chua key goi y chung co san; co
key model tao chung; bat du lieu ca nhan moi ca nhan hoa theo
khoa/bai, bo loc, lich su tim kiem/bam kanji/bam tu. Lich su chi
luu may ca nhan, khong gui may chu Marubatsu. Sau dap an model gui
kem 3 goi y tiep theo; bam goi y la gui luon.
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


def test_preset_suggestions_always_exactly_three_unique():
    r = node("([0,1,7,123456].map(s=>c.presetSuggestions(s)))")
    for items in r:
        assert len(items) == 3
        assert len(set(items)) == 3
        assert all(len(x) <= 140 for x in items)
    # Phien khac nhau tao bo goi y khac nhau.
    assert len({tuple(x) for x in r}) >= 3


def test_sanitize_model_suggestions_dedupes_and_fills_to_three():
    r = node("""({
      json: c.sanitizeSuggestions('["Hỏi một?","Hỏi một?","Hỏi hai?"]'),
      lines: c.sanitizeSuggestions('- Hỏi A?\\n2. Hỏi B?\\n3. Hỏi C?'),
      bad: c.sanitizeSuggestions(['https://example.com','API key của bạn?',''])
    })""")
    assert r["json"][:2] == ["Hỏi một?", "Hỏi hai?"]
    assert len(r["json"]) == 3
    assert r["lines"] == ["Hỏi A?", "Hỏi B?", "Hỏi C?"]
    assert len(r["bad"]) == 3
    assert all("example.com" not in x and "API key" not in x
               for x in r["bad"])


def test_answer_suggestion_block_is_stripped_before_render():
    r = node("""c.extractAnswerSuggestions(
      'こんにちは。 Chào bạn!\\n<<<MARUBATSU_SUGGESTIONS>>>' +
      '["Chào buổi tối thế nào?","Mời đi ăn thế nào?","Cảm ơn thế nào?"]' +
      '<<<END_MARUBATSU_SUGGESTIONS>>>')""")
    assert r["answer"] == "こんにちは。 Chào bạn!"
    assert "MARUBATSU_SUGGESTIONS" not in r["answer"]
    assert r["suggestions"] == [
        "Chào buổi tối thế nào?", "Mời đi ăn thế nào?",
        "Cảm ơn thế nào?"]


def test_personal_context_whitelist_and_history_types():
    r = node("""(() => {
      let h = [];
      h = c.recordLocalHistory(h, {type:'search', value:'映画', at:1});
      h = c.recordLocalHistory(h, {type:'study_kanji_click',
        value:'映 · 映画', at:2});
      h = c.recordLocalHistory(h, {type:'lookup_word_click',
        value:'映画', course:'A1-1', lesson:'Bài 5', at:3});
      h = c.recordLocalHistory(h, {type:'search', value:'映画', at:4});
      const off = c.buildSuggestionContext({personalData:false,
        studyState:{course_id:'c1', lesson_id:'l5'}, history:h});
      const on = c.buildSuggestionContext({personalData:true,
        studyState:{course_id:'c1', lesson_id:'l5',
          selected_lesson_ids:['l5','l6'], deck_filter:'unknown',
          email:'secret@example.com', apiKey:'sk-secret'},
        filters:{kanji_course:'A1-1', kanji_lesson:'Bài 5',
          lookup_course:'A1-1', lookup_lesson:'Bài 5',
          lookup_status:'Chưa thuộc'},
        history:h});
      return {h, off, on,
        promptOff: c.suggestionPrompt(off, []),
        promptOn: c.suggestionPrompt(on, [])};
    })()""")
    # Trung tim kiem duoc day len dau, khong nhan doi.
    assert [x["type"] for x in r["h"]] == [
        "search", "lookup_word_click", "study_kanji_click"]
    # Tat du lieu ca nhan: context/prompt khong chua lich su/bai.
    assert r["off"] == {"personal": False}
    assert "映画" not in r["promptOff"] and "l5" not in r["promptOff"]
    assert "chỉ tạo gợi ý chung" in r["promptOff"]
    # Bat: du khoa/bai, bo loc va ba loai lich su; khong email/key.
    assert r["on"]["study"]["lesson_id"] == "l5"
    assert r["on"]["filters"]["lookup_status"] == "Chưa thuộc"
    assert r["on"]["searches"][0]["value"] == "映画"
    assert r["on"]["study_kanji_clicks"][0]["value"] == "映 · 映画"
    assert r["on"]["lookup_word_clicks"][0]["value"] == "映画"
    assert "secret@example.com" not in r["promptOn"]
    assert "sk-secret" not in r["promptOn"]


def test_suggestion_request_goes_straight_to_user_provider():
    r = node("""c.suggestionProviderRequest(
      {baseUrl:'https://provider.example/v1', model:'m',
       apiKey:'user-key'},
      c.buildSuggestionContext({personalData:true, history:[
        {type:'search', value:'映画'}]}), [])""")
    assert r["url"] == "https://provider.example/v1/chat/completions"
    assert r["options"]["headers"]["Authorization"] == "Bearer user-key"
    body = json.loads(r["options"]["body"])
    assert "映画" in body["messages"][1]["content"]
    assert "đúng 3" in body["messages"][1]["content"]


def test_ui_exact_sequence_and_local_only_history_contract():
    # Phien moi/chuyen phien/cai dat deu lam moi hoac hien goi y.
    assert "refreshSuggestions('new-session')" in SRC
    assert "showSessionSuggestions()" in SRC
    assert "refreshSuggestions(res.ok ? 'settings-ok'" in SRC
    # Chua key/chua dat: gate tra loi -> giu 3 goi y co san, khong
    # goi provider tao goi y.
    assert "if (gateMsg) return state.suggestions;" in SRC
    # Bam chip la gui luon, khoa khi dang xu ly.
    assert "btn.addEventListener('click'" in SRC
    assert "ask(q);" in SRC
    assert "btn.disabled = !!state.processing;" in SRC
    # Sau dap an: uu tien goi y model gui kem, thieu moi goi rieng.
    assert "setSuggestions(state.pendingSuggestions, 'model-followup')" in SRC
    assert "refreshSuggestions('after-answer')" in SRC
    assert "captureAnswerSuggestions(rawAnswer, run)" in SRC
    assert "captureAnswerSuggestions(rawLegacy, run)" in SRC
    # Lich su chi localStorage; ham ghi khong fetch/API Marubatsu.
    remember = SRC.split("function rememberLocalHistory", 1)[1] \
        .split("function currentFilterSnapshot", 1)[0]
    assert "localStorage.setItem(LOCAL_HISTORY_KEY" in remember
    assert "fetch(" not in remember and "fetchJson" not in remember
    assert "marubatsu-chatbot-local-history-v1" in SRC
    # Bat lich su ca ba nguon da duyet.
    assert "type: 'search'" in SRC
    assert "type: 'study_kanji_click'" in SRC
    assert "type: 'lookup_word_click'" in SRC
    # Tat chatbot xoa lich su local.
    assert "localStorage.removeItem(LOCAL_HISTORY_KEY)" in SRC


def test_suggestion_frame_hover_pressed_then_send_without_label():
    """Chu tich duyet 10:50 14/12/2026: moi goi y la khung vien
    mong den, hover nen chuyen nhe, click chuyen manh mot nhip roi
    moi gui; khong nhan 'Goi y hoi tiep', khong hien 'da gui len'.
    """
    assert "Gợi ý hỏi tiếp" not in SRC
    assert "mb-suggestions-label" not in SRC
    assert "đã gửi lên" not in SRC
    # Vien 1px den o sang/Minimal, sang ro o toi/Minimal toi.
    assert SRC.count("--mb-suggestion-border:#111111") == 2
    assert SRC.count("--mb-suggestion-border:#E5E7EB") == 2
    assert "border:1px solid var(--mb-suggestion-border)" in SRC
    # Vien thuoc thap gon 11:27: bo tron hai dau, khong hinh chu
    # nhat cao 44px; mobile khong keo full-width.
    assert "min-height:28px" in SRC
    assert "border-radius:999px;padding:3px 12px" in SRC
    assert "#mbChatPanel .mb-suggestion-chip{flex:0 1 auto}" in SRC
    assert "border-radius:12px;padding:6px 10px" not in SRC
    # Chu tich bo sung 11:01 14/12/2026: chu goi y font nho,
    # nghieng de do chiem cho.
    assert "font-size:11.5px;font-style:italic" in SRC
    # Hover nhe surface2 chi tren thiet bi co hover; pressed/active
    # manh hon surface3, ton trong reduced-motion.
    assert ("@media(hover:hover){#mbChatPanel .mb-suggestion-chip:hover"
            ":not(:disabled):not(.is-pressed)"
            "{background:var(--mb-surface2)}}") in SRC
    assert ("#mbChatPanel .mb-suggestion-chip:active:not(:disabled),"
            "#mbChatPanel .mb-suggestion-chip.is-pressed"
            "{background:var(--mb-surface3)") in SRC
    assert "@media(prefers-reduced-motion:reduce)" in SRC
    # Exact-sequence click: khoa bam dup, gan is-pressed, cho
    # 220ms, go pressed, doi phien/dang xu ly thi huy, roi ask(q).
    render = SRC.split("function renderSuggestions()", 1)[1] \
        .split("function setSuggestions", 1)[0]
    order = [
        "state.processing || state.suggestionPressing",
        "state.suggestionPressing = true",
        "btn.classList.add('is-pressed')",
        "window.setTimeout(function ()",
        "state.suggestionPressing = false",
        "btn.classList.remove('is-pressed')",
        "sessionId !== state.currentSessionId",
        "ask(q);",
        "}, 220);",
    ]
    positions = [render.index(x) for x in order]
    assert positions == sorted(positions)
