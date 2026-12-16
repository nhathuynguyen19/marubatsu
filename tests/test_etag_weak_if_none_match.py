"""Regression: If-None-Match phai so khop yeu (RFC 9110).

Trinh tu loi (QA live #703): GET /chatbot/prompt tra ETag manh
"sha256", nhung proxy/cache co the lam yeu thanh W/"sha256" khi
bien doi noi dung (nen/giai nen). Client gui lai nguyen van dang yeu
thi server so khop manh (==) nen tra 200 kem toan bo payload thay vi
304, pha cache revalidate tren mobile. If-None-Match dung so khop
yeu: bo tien to W/ hai phia, nhan danh sach ngan phay va "*".
Cung luat cho ETag net bai (von phat dang yeu W/"lesson-chars-..."):
client gui dang manh cung opaque-tag van phai nhan 304.
"""

import uuid

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.http_etag import if_none_match_matches


def test_weak_comparison_helper():
    etag = '"abc123"'
    assert if_none_match_matches('"abc123"', etag)
    assert if_none_match_matches('W/"abc123"', etag)
    assert if_none_match_matches('"khac", W/"abc123"', etag)
    assert if_none_match_matches("*", etag)
    assert not if_none_match_matches('W/"khac"', etag)
    assert not if_none_match_matches("", etag)
    assert not if_none_match_matches(None, etag)
    # ETag phat dang yeu: dang manh cung opaque-tag van khop.
    weak = 'W/"lesson-chars-xyz"'
    assert if_none_match_matches(weak, weak)
    assert if_none_match_matches('"lesson-chars-xyz"', weak)
    assert not if_none_match_matches('W/"lesson-chars-khac"', weak)


def _chatbot_client(monkeypatch):
    from app.db import get_session
    from app.routers import chatbot_prompt as router_mod
    from app.routers.deps import get_current_user_fresh

    async def fake_payload(session):
        return {"sha256": "abc123", "content": "prompt"}

    monkeypatch.setattr(router_mod.svc, "get_active_payload", fake_payload)
    app = FastAPI()
    app.include_router(router_mod.router)
    app.dependency_overrides[get_session] = lambda: None

    class U:
        role = "user"
        is_deleted = False
        is_activated = True

    # 09:12 16/12: guest khong lay duoc prompt chatbot nua.
    app.dependency_overrides[get_current_user_fresh] = lambda: U()
    return TestClient(app)


def test_chatbot_prompt_weak_etag_revalidates_304(monkeypatch):
    client = _chatbot_client(monkeypatch)
    first = client.get("/chatbot/prompt")
    assert first.status_code == 200
    etag = first.headers["etag"]
    assert etag == '"abc123-user"'
    # Dung trinh tu loi: proxy lam yeu ETag, client gui lai dang yeu.
    for header in (etag, f"W/{etag}", f'"khac", W/{etag}', "*"):
        resp = client.get(
            "/chatbot/prompt", headers={"If-None-Match": header})
        assert resp.status_code == 304, header
        assert resp.headers["etag"] == etag
    stale = client.get(
        "/chatbot/prompt", headers={"If-None-Match": 'W/"cu"'})
    assert stale.status_code == 200


def test_lesson_characters_strong_form_of_weak_etag_304():
    from app.routers import catalog as catalog_mod
    from app.routers.deps import get_catalog_service

    class FakeCatalog:
        async def list_characters_of_lesson(self, lesson_id):
            return []

    app = FastAPI()
    app.include_router(catalog_mod.router)
    app.dependency_overrides[get_catalog_service] = lambda: FakeCatalog()
    client = TestClient(app)
    url = f"/catalog/lessons/{uuid.uuid4()}/characters"
    first = client.get(url)
    assert first.status_code == 200
    etag = first.headers["etag"]
    assert etag.startswith('W/"lesson-chars-')
    strong = etag[2:]
    for header in (etag, strong, f'"khac", {strong}', "*"):
        resp = client.get(url, headers={"If-None-Match": header})
        assert resp.status_code == 304, header
    stale = client.get(url, headers={"If-None-Match": 'W/"khac"'})
    assert stale.status_code == 200
