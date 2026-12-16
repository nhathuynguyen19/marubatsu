"""Regression 09:12 16/12/2026: chatbot timeline + Copy Markdown
theo quyen hien thi (Chu tich chot).

Exact-sequence: guest khong bat duoc chatbot du sua UI/goi thang
API (prompt 401, khong lo noi dung/viewer); user thuong chi output
cuoi (khong thinking/output trung gian/tool trong DOM); manager/
admin thay timeline day du theo thu tu su kien tung vong
thinking -> intermediate -> tool -> thinking -> final; final co
nut Copy Markdown chi copy final. Ha quyen manager->user phai doi
ETag de cache cu khong giu timeline.
"""
import pathlib

from fastapi import FastAPI
from fastapi.testclient import TestClient

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/assets/chatbot.js").read_text(encoding="utf-8")
ROUTER = (ROOT / "app/routers/chatbot_prompt.py").read_text(encoding="utf-8")


def _client(monkeypatch, role=None):
    from app.db import get_session
    from app.routers import chatbot_prompt as router_mod
    from app.routers.deps import get_current_user_fresh

    async def fake_payload(session):
        return {"sha256": "abc123", "content": "PROMPT-ACTIVE",
                "prompt_version": "v-test"}

    monkeypatch.setattr(router_mod.svc, "get_active_payload", fake_payload)
    from app.routers.deps import get_auth_service, service_error_handler
    from app.services.errors import AuthenticationError, ServiceError

    class FakeAuth:
        def decode_access_token(self, *, token):
            raise AuthenticationError("Access token không hợp lệ.",
                                      reason="invalid_token")

    app = FastAPI()
    app.add_exception_handler(ServiceError, service_error_handler)
    app.include_router(router_mod.router)
    app.dependency_overrides[get_session] = lambda: None
    app.dependency_overrides[get_auth_service] = lambda: FakeAuth()
    if role is not None:
        class U:
            pass
        u = U()
        u.role = role
        u.is_deleted = False
        u.is_activated = True
        app.dependency_overrides[get_current_user_fresh] = lambda: u
    return TestClient(app, raise_server_exceptions=False)


def test_guest_cannot_fetch_chatbot_prompt_or_viewer(monkeypatch):
    client = _client(monkeypatch, role=None)
    resp = client.get("/chatbot/prompt")
    assert resp.status_code == 401
    assert "PROMPT-ACTIVE" not in resp.text
    assert "viewer" not in resp.text
    # Token gia / header tu che role khong la duong lach.
    resp2 = client.get("/chatbot/prompt", headers={
        "Authorization": "Bearer token-gia",
        "X-Role": "admin",
    })
    assert resp2.status_code == 401
    assert "PROMPT-ACTIVE" not in resp2.text


def test_role_matrix_viewer_timeline_flag(monkeypatch):
    for role, timeline in (("user", False), ("manager", True),
                           ("admin", True)):
        client = _client(monkeypatch, role=role)
        resp = client.get("/chatbot/prompt")
        assert resp.status_code == 200, role
        body = resp.json()
        assert body["viewer"] == {"role": role, "timeline": timeline}
        assert body["content"] == "PROMPT-ACTIVE"


def test_downgrade_changes_etag_so_cached_timeline_not_reused(monkeypatch):
    mgr = _client(monkeypatch, role="manager")
    first = mgr.get("/chatbot/prompt")
    etag_mgr = first.headers["etag"]
    assert "manager" in etag_mgr
    user = _client(monkeypatch, role="user")
    resp = user.get("/chatbot/prompt",
                    headers={"If-None-Match": etag_mgr})
    assert resp.status_code == 200
    assert resp.json()["viewer"]["timeline"] is False
    assert resp.headers["etag"] != etag_mgr


def test_prompt_endpoint_requires_fresh_db_user():
    body = ROUTER.split('@router.get("/chatbot/prompt")')[1]
    assert "get_current_user_fresh" in body
    assert "viewer" in body and "timeline" in body


def test_client_gate_guest_and_user_final_only():
    # Guest: khong token thi khong goi provider, hien cong dang nhap.
    assert "verifyChatAccess" in SRC
    assert "chatAccess" in SRC
    ask = SRC.split("function ask(question, opts)")[1].split(
        "function askLegacy")[0]
    assert "verifyChatAccess" in ask
    # User thuong: partial trung gian khong render vao DOM.
    assert "timelineAllowed" in SRC
    render = SRC.split("function renderPartial(run)")[1].split(
        "function finalizeStopped")[0]
    assert "timelineAllowed" in render
    # Reasoning/tool chi tao part khi timeline duoc phep.
    assert "appendReasoningText" in SRC
    reasoning = SRC.split("function appendReasoningText(run, text)")[1].split(
        "function wireSideDropA11y")[0]
    assert "timelineAllowed" in reasoning
    tool = SRC.split("function appendToolDrop(run, label, bodyText)")[1].split(
        "function startThinkingPanel")[0]
    assert "timelineAllowed" in tool


def test_client_timeline_parts_in_event_order_and_copy_markdown():
    # Part theo seq, intermediate dong bang khi tool call toi.
    assert "mb-intermediate" in SRC
    assert "data-part-type" in SRC or "dataset.partType" in SRC
    assert "freezeIntermediate" in SRC
    execute = SRC.split("function executeCalls(calls, msg)")[1].split(
        "function absorbCited")[0]
    assert "freezeIntermediate" in execute
    # Thinking tung vong rieng, khong gom mot drop.
    assert "beginRound" in SRC
    # Copy Markdown chi final + aria-live + fallback.
    # Chu tich 09:23 16/12: nut Copy chi icon, khong chu Copy;
    # trang thai da copy bang icon check + tooltip/aria-live.
    assert "mb-copy-markdown" in SRC
    assert "⧉ Copy Markdown" not in SRC
    assert "✓ Đã copy" not in SRC
    copy_fn = SRC.split("function appendCopyMarkdown")[1].split(
        "function startThinkingPanel")[0] if (
        "function startThinkingPanel" in SRC.split(
            "function appendCopyMarkdown")[1]) else SRC.split(
        "function appendCopyMarkdown")[1].split("/* Thinking")[0]
    assert "mb-copy-icon" in copy_fn
    assert 'aria-hidden="true"' in copy_fn or "aria-hidden" in copy_fn
    assert "aria-label" in copy_fn and "Copy Markdown" in copy_fn
    assert "title" in copy_fn
    assert "Đã copy" in copy_fn  # chi trong aria-live/tooltip
    assert "mb-copy-check" in copy_fn
    assert "navigator.clipboard" in SRC
    assert "appendCopyMarkdown" in SRC
    # Status aria-live an thi giac (khong hien chu canh nut icon).
    status_css = SRC.split(".mb-copy-status{")[1].split("}")[0]
    assert "clip" in status_css or "width:1px" in status_css
    # Nut icon vuong, focus-visible ro.
    btn_css = SRC.split("#mbChatPanel .mb-copy-markdown{")[1].split("}")[0]
    assert "width:36px" in btn_css and "padding:0" in btn_css
    assert ".mb-copy-markdown:focus-visible" in SRC
    # Personal docs qua auth API, guest khong goi.
    personal = SRC.split("function loadPersonalDocs()")[1].split(
        "function refreshContextMetadata")[0]
    assert "MarubatsuAuth" in personal


def test_thinking_header_yellow_text_no_yellow_background():
    # Chu tich dinh chinh 09:23 16/12: mau vang la CHU header
    # thinking, khong phai div nen vang; noi dung thinking ben
    # trong khong nhuom vang; final khong dong khung; khong hang
    # cham o dau timeline.
    assert ".mb-thinking-drop>summary{color:#A16207" in SRC
    assert ".dark .mb-thinking-drop>summary{color:#FDE68A" in SRC
    thinking = SRC.split(".mb-thinking-drop>summary{")[1].split(
        ".mb-intermediate{")[0]
    assert "background" not in thinking
    assert "#FEF3C7" not in thinking and "#453A12" not in thinking
    reasoning = SRC.split(".mb-reasoning-text{")[1].split("}")[0]
    assert "font-style:italic" in reasoning
    assert "#A16207" not in reasoning and "background" not in reasoning
    # Final (.mb-answer) khong khung: khong border/background.
    answer = SRC.split(".mb-answer{")[1].split("}")[0]
    assert "border" not in answer and "background" not in answer
    # Khong hang cham/pulse o dau timeline: stack khong tao pulse.
    stack = SRC.split("function startThinkingPanel(run)")[1].split(
        "function finishThinkingPanel")[0]
    assert "pulse" not in stack
