"""Regression 09:21-09:30 16/12/2026: mock chatbot timeline duoc
Chu tich duyet ("ok").

- Header thinking chu vang, khong div nen vang; final khong khung;
  khong hang cham o dau timeline.
- Nut Copy chi icon copy, khong chu/khung div.
- Placeholder input la suggestion chu nghieng (preset khi chua API,
  model khi co), dai cat dau ba cham khong tran.
- Suggestion toan bo mot hang keo ngang (chuot/tay), nut nho ben
  phai qua goi y tiep, toi cuoi mui ten bien mat; moi div goi y
  nen xam rieng, de phan biet o input.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def test_thinking_yellow_text_final_unframed_no_dots():
    assert ".mb-thinking-drop>summary{color:#A16207" in SRC
    assert ".dark .mb-thinking-drop>summary{color:#FDE68A" in SRC
    thinking = SRC.split(".mb-thinking-drop>summary{")[1].split(
        ".mb-intermediate{")[0]
    assert "background" not in thinking
    assert "#FEF3C7" not in thinking and "#453A12" not in thinking
    answer = SRC.split(".mb-answer{")[1].split("}")[0]
    assert "border" not in answer and "background" not in answer
    stack = SRC.split("function startThinkingPanel(run)")[1].split(
        "function finishThinkingPanel")[0]
    assert "pulse" not in stack


def test_copy_icon_only_no_frame():
    copy = SRC.split("function appendCopyMarkdown")[1].split(
        "function startThinkingPanel")[0]
    assert "'mb-copy-markdown', '⧉'" in copy
    assert "⧉ Copy Markdown" not in copy
    assert "btn.title = 'Copy Markdown'" in copy
    assert "aria-label', 'Copy Markdown" in copy
    css = SRC.split("#mbChatPanel .mb-copy-markdown{")[1].split("}")[0]
    assert "width:44px" in css and "height:44px" in css
    assert "background:transparent" in css
    assert "border:0" in css


def test_placeholder_is_first_suggestion_italic_ellipsis():
    render = SRC.split("function renderSuggestions()")[1].split(
        "function setSuggestions")[0]
    assert "els.input.placeholder = ph.length > room" in render
    assert "+ '…'" in render
    assert "input.placeholder = presetSuggestions(Date.now())[0]" in SRC
    assert "Hỏi từ, ngữ pháp, kanji, bài học…" not in SRC
    ph = SRC.split(".mb-composer textarea::placeholder{")[1].split("}")[0]
    assert "font-style:italic" in ph
    assert "white-space:nowrap" in ph
    assert "overflow:hidden" in ph
    assert "text-overflow:ellipsis" in ph


def test_suggestion_row_drag_next_arrow_gray_chips():
    render = SRC.split("function renderSuggestions()")[1].split(
        "function setSuggestions")[0]
    assert "mb-suggestions-track" in render
    assert "mb-suggestions-next" in render
    assert "scrollBy" in render
    assert "pointerdown" in render and "pointermove" in render
    assert "updateSuggestionNext" in render
    # Mot hang keo ngang, khong wrap.
    track = SRC.split(".mb-suggestions-track{")[1].split("}")[0]
    assert "display:flex" in track and "flex-wrap:nowrap" in track
    assert "overflow-x:auto" in track
    assert "touch-action:pan-x" in track
    # Chip nen xam rieng, bo nho phan biet input vien thuoc.
    chip = SRC.split("#mbChatPanel .mb-suggestion-chip{")[1].split("}")[0]
    assert "background:#E5E7EB" in chip
    assert "border-radius:10px" in chip
    assert "flex:0 0 auto" in chip
    assert "white-space:nowrap" in chip
    dark = SRC.split(".dark #mbChatPanel .mb-suggestion-chip{")[1].split("}")[0]
    assert "background:#2B2E33" in dark
    # Mui ten an khi toi cuoi/khong tran.
    assert "next.hidden" in render
    assert "scrollWidth" in render and "clientWidth" in render
