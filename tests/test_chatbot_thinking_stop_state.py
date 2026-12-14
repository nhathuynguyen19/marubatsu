"""Regression 18:14 14/12/2026: chatbot khong thay dong suy luan/dung
tool; tra loi xong nut Dung khong ve nut Gui nhu request ngam.

- Stream SSE: [DONE] la moc ket thuc chuan, khong cho provider dong
  socket (keepalive lam timer idle khong bao gio het -> nut Dung ket).
- Duong legacy RAG (model khong ho tro tool / supportsTools=false)
  van phai co panel "Dang suy nghi" + dong tra cuu nhu duong tool.
- supportsTools=false khong duoc dinh qua khi doi provider/model.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def _fn(name):
    m = re.search(r"function %s\(" % name, SRC)
    assert m, name
    nxt = SRC.find("\n  function ", m.start() + 10)
    return SRC[m.start():nxt if nxt != -1 else len(SRC)]


def test_sse_done_terminates_stream_without_socket_close():
    body = _fn("providerFetch")
    assert "data === '[DONE]'" in body
    # [DONE] phai chot stream (resolve/cancel reader), khong return bo qua
    assert not re.search(r"data === '\[DONE\]'\) return;", body)
    assert "reader.cancel" in body or "streamDone" in body


def test_legacy_path_shows_thinking_and_lookup_line():
    body = _fn("askLegacy")
    assert "mb-thinking" in body or "ensureThinkingPanel" in body
    assert "Đã suy nghĩ" in body or "finishThinkingPanel" in body


def test_supports_tools_reset_when_model_or_provider_changes():
    body = _fn("saveSettings")
    assert "supportsTools: prevArch.supportsTools" not in body
    assert "supportsTools" in body and "null" in body
