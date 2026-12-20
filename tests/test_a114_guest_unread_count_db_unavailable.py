"""A114 regression: guest announcements reads + DB unavailable.

President decision 20/12/2026: guests blocked from announcements
endpoints (guest bell removed), rejected before DB. Authenticated
DB failure: 503 {code: service_error, message}, no detail.
Authenticated working-DB payload unchanged.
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


def test_guest_rejected_before_db(failing_client):
    # FailingSvc would 503 if reached; 401 proves guest gate is first.
    for path in ["/announcements/unread-count", "/announcements"]:
        r = failing_client.get(path)
        assert r.status_code == 401, (path, r.text)
        body = r.json()
        assert body["code"] == "authentication_error"
        assert "detail" not in body


def test_authenticated_unread_count_unchanged(working_client):
    from app.main import app
    from app.routers.deps import get_optional_user_id
    import uuid
    app.dependency_overrides[get_optional_user_id] = lambda: uuid.uuid4()
    r = working_client.get("/announcements/unread-count")
    assert r.status_code == 200, r.text
    assert r.json()["unread_count"] == 1
    assert r.json()["total_published"] == 2
    assert r.headers.get("etag") == '"stage0-etag"'


def test_authenticated_db_unavailable_503(failing_client):
    from app.main import app
    from app.routers.deps import get_optional_user_id
    import uuid
    app.dependency_overrides[get_optional_user_id] = lambda: uuid.uuid4()
    r = failing_client.get("/announcements/unread-count")
    assert r.status_code == 503, r.text
    assert r.json()["code"] == "service_error"
    assert "detail" not in r.json()
