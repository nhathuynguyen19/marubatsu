"""Regression 19:03 16/12/2026: bug cuon chatbot khi stream.

Chu tich bao: model dang thinking/tra loi ma nguoi dung luot len
doc thi giao dien tu keo xuong trong luc stream; dung yeu cau la
khong tu keo xuong khi dang stream neu nguoi dung da luot len,
chi tu cuon xuong khi tra loi xong. Thinking dai khong duoc co
scroll doc rieng long nhau, hien gon trong luong chat.

Exact-sequence khoa o day (runtime Playwright do that): chunk
reasoning/partial/tool giua chung chi duoc follow khi nguoi dung
con o gan cuoi (co userScrolledUp theo su kien scroll that, khong
do khoang cach sau khi noi dung da dai ra); final/stopped/error
moi force cuon xuong va xoa co.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def _fn(name):
    m = re.search(r"function " + name + r"\([^)]*\) \{", SRC)
    assert m, name
    start = m.end()
    depth = 1
    i = start
    while depth:
        if SRC[i] == "{":
            depth += 1
        elif SRC[i] == "}":
            depth -= 1
        i += 1
    return SRC[start:i - 1]


def test_stream_follow_respects_user_scrolled_up():
    body = _fn("followStreamBottom")
    assert "userScrolledUp" in body
    # Da luot len thi chunk stream khong duoc keo xuong.
    assert "if (userScrolledUp) return;" in body
    assert "scrollMsgsBottom(true)" in body


def test_scroll_listener_tracks_user_position():
    # Co cap nhat theo su kien scroll that tren vung tin nhan:
    # xa cuoi = da luot len, ve gan cuoi = follow lai.
    assert "els.scroll.addEventListener('scroll'" in SRC
    assert "userScrolledUp = true;" in SRC
    assert "scrollHeight - box.scrollTop - box.clientHeight" in SRC
    # Luot len ke ca khi con gan cuoi (thinking dai duoi khung
    # nhin) van bat co; chi ve sat day moi tat.
    assert "box.scrollTop < lastChatScrollTop - 2" in SRC
    assert "dist <= 2 && box.scrollTop > lastChatScrollTop" in SRC
    # Cu chi luot len that bat co ke ca khi van sat day.
    assert "addEventListener('wheel'" in SRC
    assert "e.deltaY < 0) userScrolledUp = true;" in SRC
    assert "addEventListener('touchmove'" in SRC


def test_streaming_callers_do_not_force_scroll():
    # Reasoning chunk, tool drop, intermediate, vong moi, partial
    # answer: chi follow co dieu kien, khong force scrollMsgsBottom.
    for name in ("appendReasoningText", "appendToolDrop",
                 "freezeIntermediate", "beginRound", "renderPartial"):
        body = _fn(name)
        assert "followStreamBottom()" in body, name
        assert "scrollMsgsBottom()" not in body, name


def test_final_paths_still_force_scroll_and_clear_flag():
    body = _fn("scrollMsgsBottom")
    assert "if (!stream) userScrolledUp = false;" in body
    # rAF stream kiem lai co luc thuc thi (luot len sau chunk).
    assert "if (stream && userScrolledUp) return;" in body
    assert "box.scrollTop = box.scrollHeight" in body
    # Final xong (showAnswer), dung, loi: van force cuon xuong.
    assert SRC.count("scrollMsgsBottom()") >= 8


def test_a129_addmsg_and_keyboard_do_not_force_during_stream():
    # A129 24/12/2026: live (main) thieu followStreamBottom nen
    # vong tool keo xuong; tren dev con hai duong force giua
    # stream — bong moi (addMsg: thinking/tool/tom tat) va mo
    # ban phim mobile — deu phai follow co dieu kien khi dang
    # processing, khong xoa co userScrolledUp.
    add_msg = _fn("addMsg")
    assert "if (state.processing) followStreamBottom();" in add_msg
    assert "else scrollMsgsBottom();" in add_msg
    kb = _fn("syncMobileKeyboardViewport")
    assert "if (state.processing) followStreamBottom();" in kb


def test_long_thinking_has_no_nested_vertical_scroll():
    reasoning = SRC.split(".mb-reasoning-text{")[1].split("}")[0]
    assert "max-height" not in reasoning
    assert "overflow:auto" not in reasoning
    assert "overflow-y:auto" not in reasoning
    assert "overflow-y:scroll" not in reasoning
    # Van doc duoc trong luong chat: chu nghieng, xuong dong mem.
    assert "white-space:pre-wrap" in reasoning
    assert "font-style:italic" in reasoning
