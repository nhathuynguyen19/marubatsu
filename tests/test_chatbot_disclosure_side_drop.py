"""Regression 22:10 15/12/2026: bo "Dang suy nghi" trung phia duoi;
thinking mot side drop > rieng, moi tool thuc thi mot side drop >
rieng, khong khung div body mo rong.

Event thinking/tool/final tach ro cho UI disclosure: trang thai cho
chi nam trong thinking drop, bong dap an an toi khi co noi dung/
final/loi that; moi tool call model tra ve tao mot drop rieng chua
truy van + so ket qua, mo rong duoc, khong gom vao mot khung chung.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")


def _body(start, end):
    return SRC.split(start)[1].split(end)[0]


def test_thinking_is_own_side_drop_without_frame_or_duplicate_bubble():
    helper = _body("function startThinkingPanel(run)",
                   "function finishThinkingPanel")
    # Thinking la mot details side-drop rieng trong stack khong khung.
    assert "mb-disclosure-stack" in helper
    assert "mb-side-drop mb-thinking-drop" in helper
    assert "Đang suy nghĩ · 0s…" in helper
    # Bong dap an khong con ghi "Dang suy nghi..." trung phia duoi:
    # tao rong + an toi khi co noi dung that.
    assert "addMsg('bot', 'Đang suy nghĩ…')" not in SRC
    assert "hideAnswerBubble(run)" in helper
    # Khong con khung div bao thinking/tool-list chung.
    assert ".mb-thinking{border:" not in SRC
    assert ".mb-tool-list{border-top:" not in SRC
    assert "mb-side-drop" in SRC and "border:0" in SRC.split(
        ".mb-side-drop{")[1].split("}")[0]


def test_each_tool_execution_gets_own_side_drop():
    tools = _body("function askWithTools(question, run)",
                  "function ask(question, opts)")
    execute = tools.split("function executeCalls")[1].split(
        "function absorbCited")[0]
    # Moi tool thuc thi: mot drop rieng qua helper chung, chua
    # nhan tool + truy van + so ket qua trong body mo rong.
    assert "appendToolDrop(run" in execute
    helper = _body("function appendToolDrop(run", "function startThinkingPanel")
    assert "mb-side-drop mb-tool-drop" in helper
    assert "details" in helper and "summary" in helper
    assert "mb-side-drop-body" in helper
    # Legacy du phong cung dung drop rieng, ghi ro he thong tra cuu.
    legacy = _body("function askLegacy(question, run, opts)",
                   "function appendInline")
    assert "appendToolDrop(run" in legacy
    assert "hệ thống tra cứu dự phòng" in legacy


def test_waiting_status_stays_in_thinking_drop_not_answer_bubble():
    # Trang thai cho (tra cuu/tra loi/model suy nghi/cho provider)
    # khong ghi vao bong dap an phia duoi nua.
    for dup in ("thinking.textContent = 'Đang tra cứu…'",
                "thinking.textContent = 'Đang suy nghĩ…'",
                "run.thinking.textContent = 'Model đang suy nghĩ…'",
                "run.thinking.textContent = msg"):
        assert dup not in SRC, dup
    # 09:12 16/12 phan quyen: user thuong khong co thinking drop
    # nen bong cho chung "Đang trả lời…" la trang thai duy nhat;
    # manager/admin van chi trang thai trong thinking drop.
    assert "run.thinking.textContent = 'Đang trả lời…'" in SRC
    assert "setThinkingNote(run" in SRC
    # Noi dung that/final/loi/dung moi hien bong dap an.
    assert "revealAnswerBubble(run)" in SRC


def test_side_drop_a11y_aria_expanded_and_touch_target():
    # Chu tich 22:10: a11y keyboard/aria-expanded, squircle/spacing.
    # Summary native Enter/Space; aria-expanded dong bo toggle;
    # vung cham summary >= 44px, spacing luoi 8pt.
    assert "function wireSideDropA11y(" in SRC
    helper = _body("function wireSideDropA11y(", "function startThinkingPanel")
    assert "aria-expanded" in helper and "'toggle'" in helper
    assert "wireSideDropA11y(drop)" in SRC
    summary_css = SRC.split(".mb-side-drop>summary{")[1].split("}")[0]
    assert "min-height:44px" in summary_css
    assert "gap:8px" in summary_css
    assert ".mb-side-drop>summary:focus-visible" in SRC
