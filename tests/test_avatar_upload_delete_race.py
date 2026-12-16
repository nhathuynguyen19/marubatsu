"""Race upload/xóa avatar song song cùng user.

Hai upload song song cùng đọc avatar_url bản chụp cũ nên cùng tính
version -> cùng key R2 ghi đè nhau, cả hai trả cùng URL nhưng nội
dung là của lượt ghi sau. Xóa chạy đua upload liệt kê prefix thấy
object mới vừa put (DB chưa trỏ sang) và xóa luôn, DB sau đó trỏ
tới object không còn tồn tại.
"""

import asyncio
from types import SimpleNamespace
from uuid import uuid4

from app.routers import auth as auth_router

WEBP = b"RIFF\x04\x00\x00\x00WEBP"


class FakeRequest:
    headers = {"content-type": "application/octet-stream"}

    async def body(self):
        return WEBP


class Store:
    def __init__(self, avatar_url=None):
        self.avatar_url = avatar_url
        self.objects = {}
        if avatar_url:
            self.objects[avatar_url.rsplit("/", 1)[-1]] = b"old"


def _install(monkeypatch, store):
    monkeypatch.setattr(auth_router.settings, "r2_endpoint", "https://r2.test")
    monkeypatch.setattr(auth_router.settings, "r2_bucket", "avatars")
    monkeypatch.setattr(
        auth_router.settings, "r2_public_url", "https://cdn.test"
    )
    monkeypatch.setattr(auth_router.settings, "r2_public_base_url", "")

    async def fake_put(settings, key, data, content_type):
        await asyncio.sleep(0.02)
        store.objects[key.rsplit("/", 1)[-1]] = data

    async def fake_delete_objects(settings, user_id, keep_key=None,
                                  avatar_url=None):
        # Bản thật liệt kê prefix rồi mới xóa từng object: chụp
        # danh sách lúc vào, object put trong lúc chờ không nằm
        # trong danh sách (hoặc bị liệt kê thấy nếu put xong trước).
        names = list(store.objects)
        await asyncio.sleep(0.03)
        keep = keep_key.rsplit("/", 1)[-1] if keep_key else None
        for name in names:
            if name != keep:
                del store.objects[name]

    monkeypatch.setattr(auth_router, "r2_put", fake_put)
    monkeypatch.setattr(
        auth_router, "delete_user_avatar_objects", fake_delete_objects
    )

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, model, user_id):
            return SimpleNamespace(id=user_id, avatar_url=store.avatar_url)

        async def execute(self, stmt):
            params = stmt.compile().params
            if "avatar_url" in params:
                store.avatar_url = params["avatar_url"]

        async def commit(self):
            pass

    import app.db

    monkeypatch.setattr(app.db, "AsyncSessionLocal", FakeSession)


def _user(store):
    return SimpleNamespace(id=uuid4(), avatar_url=store.avatar_url)


def test_parallel_uploads_get_distinct_versions(monkeypatch):
    store = Store("https://cdn.test/avatars/u/1.webp")
    _install(monkeypatch, store)
    user = _user(store)
    upload = auth_router.upload_avatar.__wrapped__

    async def run():
        return await asyncio.gather(
            upload(FakeRequest(), user=user),
            upload(FakeRequest(), user=user),
        )

    first, second = asyncio.run(run())
    assert first["key"] != second["key"]
    assert store.avatar_url in (first["avatar_url"], second["avatar_url"])
    # DB trỏ tới object còn tồn tại, object cũ đã dọn.
    assert store.avatar_url.rsplit("/", 1)[-1] in store.objects
    assert len(store.objects) == 1


def test_delete_racing_upload_keeps_db_consistent(monkeypatch):
    store = Store("https://cdn.test/avatars/u/1.webp")
    _install(monkeypatch, store)
    user = _user(store)
    upload = auth_router.upload_avatar.__wrapped__
    delete = auth_router.delete_avatar.__wrapped__

    async def run():
        return await asyncio.gather(
            upload(FakeRequest(), user=user),
            delete(FakeRequest(), user=user),
        )

    asyncio.run(run())
    # Tuần tự hóa: hoặc upload xong rồi xóa hết, hoặc xóa xong rồi
    # upload tạo mới — DB không bao giờ trỏ tới object đã bị xóa.
    if store.avatar_url is None:
        assert store.objects == {}
    else:
        assert store.avatar_url.rsplit("/", 1)[-1] in store.objects


def test_upload_then_delete_still_works(monkeypatch):
    store = Store()
    _install(monkeypatch, store)
    user = _user(store)
    upload = auth_router.upload_avatar.__wrapped__
    delete = auth_router.delete_avatar.__wrapped__

    async def run():
        result = await upload(FakeRequest(), user=user)
        user.avatar_url = result["avatar_url"]
        return result, await delete(FakeRequest(), user=user)

    result, deleted = asyncio.run(run())
    assert result["key"].endswith("/1.webp")
    assert deleted == {"avatar_url": None}
    assert store.avatar_url is None
    assert store.objects == {}
