"""Regression 08:26 16/12/2026: drop Suy nghi khong neu nhan
"Luồng suy nghĩ từ nhà cung cấp:"; chi hien reasoning that.
Provider khong tra reasoning van ghi gioi han trung thuc.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def _fn(name, next_name):
    return SRC.split(f"function {name}")[1].split(
        f"function {next_name}")[0]


def test_no_source_label_anywhere_in_chatbot_source():
    assert "Luồng suy nghĩ từ nhà cung cấp" not in SRC


def test_reasoning_delta_hides_note_so_only_reasoning_shows():
    body = _fn("appendReasoningText(run, text)", "wireSideDropA11y")
    assert "run.reasoningEl.textContent = shown" in body
    assert "run.reasoningEl.hidden = false" in body
    # Note trang thai/gioi thieu nguon phai an khi reasoning that den.
    assert re.search(
        r"run\.thinkingNote\.textContent\s*=\s*''", body)
    assert "run.thinkingNote.hidden = true" in body


def test_finish_with_reasoning_keeps_note_hidden():
    body = SRC.split("run.finishThinking = function ()")[1].split(
        "};\n    }")[0]
    assert "run.hasReasoning" in body
    assert re.search(
        r"run\.thinkingNote\.textContent\s*=\s*''", body)
    assert "run.thinkingNote.hidden = true" in body


def test_finish_without_reasoning_still_shows_honest_limit():
    body = SRC.split("run.finishThinking = function ()")[1].split(
        "};\n    }")[0]
    assert "không trả luồng suy nghĩ" in body
    assert "run.thinkingNote.hidden = false" in body


def test_status_note_reappears_when_set_before_reasoning():
    body = _fn("setThinkingNote(run, text)", "appendReasoningText")
    assert "run.thinkingNote.hidden = false" in body
