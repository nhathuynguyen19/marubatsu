"""A114 regression: guest announcements reads + DB unavailable.

Guest access is by design (guest bell computes unread locally from
total_published/published_ids; see exact-sequence bell tests). The
defect was DB failure surfacing as 500 internal_error. Contract now:
503 {code: service_error, message} with no detail, for both public
GETs; authenticated-shaped payload path unchanged when DB works.
"""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

os.environ.setdefault(
    "SECRET_KEY", "a114-regression-test-secret-key-32chars"
)


class _FailingSvc:
    async def unread(self, *, user_id=None):
        raise OperationalError("SELECT", {}, Exception("db down"))

    async def etag(self, *, user_id=None, unread_count=None):
        raise OperationalError("SELECT", {}, Exception("db down"))

    async def list_public(self, *, user_id=None, limit=20, cursor=None):
        raise OperationalError("SELECT", {}, Exception("db down"))


class _WorkingSvc:
    async def unread(self, *, user_id=None):
        if user_id is None:
            return {"total_published": 2, "published_ids": ["a", "b"]}
        return {"unread_count": 1, "total_published": 2}

    async def etag(self, *, user_id=None, unread_count=None):
        return '"stage0-etag"'

    async def list_public(self, *, user_id=None, limit=20, cursor=None):
        return {"items": [], "etag": '"stage0-etag"'}


def _client(svc):
    from app.main import app
    from app.routers.announcements import _svc

    app.dependency_overrides[_svc] = lambda: svc
    return app


@pytest.fixture()
def failing_client():
    app = _client(_FailingSvc())
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def working_client():
    app = _client(_WorkingSvc())
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
    app.dependency_overrides.clear()


def test_guest_unread_count_db_unavailable_503_not_500(failing_client):
    r = failing_client.get("/announcements/unread-count")
    assert r.status_code == 503, r.text
    body = r.json()
    assert body["code"] == "service_error"
    assert "message" in body and "detail" not in body


def test_guest_list_db_unavailable_503_not_500(failing_client):
    r = failing_client.get("/announcements")
    assert r.status_code == 503, r.text
    assert r.json()["code"] == "service_error"


def test_guest_unread_count_working_db_unchanged(working_client):
    r = working_client.get("/announcements/unread-count")
    assert r.status_code == 200, r.text
    assert r.json()["total_published"] == 2
    assert r.json()["published_ids"] == ["a", "b"]
    assert r.headers.get("etag") == '"stage0-etag"'
