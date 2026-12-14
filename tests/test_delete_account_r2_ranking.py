"""Regression DPIA 14/12 — xóa tài khoản phải sạch cả R2 + xếp hạng.

Trình tự lỗi cũ: tài khoản có điểm xếp hạng bấm xóa -> vỡ FK
ranking_events/ranking_league_members (FK trơn, không CASCADE) nên
không xóa được; ảnh avatar trên R2 không bao giờ bị xóa (chỉ gỡ
avatar_url) nên còn truy cập được qua bucket công khai. Đổi avatar
cũng để lại object cũ.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import date, datetime, timezone
from urllib.parse import parse_qs, unquote, urlparse

import httpx
import pytest

from app import avatar_r2
from app.models import RankingEvent, RankingLeagueMember
from app.services.errors import AuthenticationError
from tests.test_auth import PASSWORD, register_user
from tests.world import World, run


class _Settings:
    r2_endpoint = "https://example.r2.cloudflarestorage.com"
    r2_bucket = "marubatsu-avatars"
    r2_access_key_id = "test-access"
    r2_secret_access_key = "test-secret"


class _FakeR2:
    """Kho object trong bộ nhớ: PUT/DELETE/GET list như S3/R2."""

    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.calls: list[tuple[str, str]] = []

    def install(self, monkeypatch):
        store = self

        class FakeResponse:
            def __init__(self, status_code=200, content=b""):
                self.status_code = status_code
                self.content = content
                self.text = content.decode("utf-8", "replace")

        class FakeClient:
            def __init__(self, timeout):
                pass

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def request(self, method, url, content=None, headers=None):
                parsed = urlparse(url)
                path = unquote(parsed.path)
                # /<bucket>/<key>
                key = path.split("/", 2)[2] if path.count("/") >= 2 else ""
                store.calls.append((method, key or path))
                if method == "PUT":
                    store.objects[key] = content or b""
                    return FakeResponse(200)
                if method == "DELETE":
                    store.objects.pop(key, None)
                    return FakeResponse(204)
                if method == "GET":
                    prefix = parse_qs(parsed.query)["prefix"][0]
                    keys = sorted(
                        k for k in store.objects if k.startswith(prefix)
                    )
                    body = (
                        '<?xml version="1.0" encoding="UTF-8"?>'
                        "<ListBucketResult>"
                        + "".join(
                            f"<Contents><Key>{k}</Key></Contents>"
                            for k in keys
                        )
                        + "<IsTruncated>false</IsTruncated>"
                        "</ListBucketResult>"
                    ).encode()
                    return FakeResponse(200, body)
                raise AssertionError(method)

        monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
        return self


def _ranking_rows(w: World, user_id):
    event = RankingEvent(
        id=uuid.uuid4(),
        user_id=user_id,
        word_id=None,
        kind="grade_good",
        points=10,
        dedupe_key=f"test:{user_id}",
        local_date=date(2026, 12, 14),
        week_key="2026-W51",
        month_key="2026-12",
        occurred_at=datetime(2026, 12, 14, tzinfo=timezone.utc),
    )
    member = RankingLeagueMember(
        user_id=user_id, week_key="2026-W51", league=1, group_no=0
    )
    w.store.table(RankingEvent)[event.id] = event
    w.store.table(RankingLeagueMember)[(user_id, "2026-W51")] = member
    return event, member


def test_change_and_delete_avatar_remove_r2_objects(monkeypatch):
    r2 = _FakeR2().install(monkeypatch)
    settings = _Settings()
    uid = uuid.uuid4()
    other = uuid.uuid4()

    async def seq():
        await avatar_r2.r2_put(
            settings, f"avatars/{uid}/1.webp", b"old"
        )
        await avatar_r2.r2_put(
            settings, f"avatars/{other}/1.webp", b"other"
        )
        # Đổi avatar: ảnh mới lên, object cũ bị xóa, người khác nguyên.
        await avatar_r2.r2_put(
            settings, f"avatars/{uid}/2.png", b"new", "image/png"
        )
        removed = await avatar_r2.delete_user_avatar_objects(
            settings, uid, keep_key=f"avatars/{uid}/2.png"
        )
        assert removed == 1
        assert set(r2.objects) == {
            f"avatars/{uid}/2.png",
            f"avatars/{other}/1.webp",
        }
        # Xóa avatar: object thật biến mất (không chỉ gỡ URL).
        removed = await avatar_r2.delete_user_avatar_objects(
            settings,
            uid,
            avatar_url=f"https://pub.example/avatars/{uid}/2.png",
        )
        assert removed == 1
        assert set(r2.objects) == {f"avatars/{other}/1.webp"}
        # Gửi lại lần nữa: idempotent, không lỗi.
        assert (
            await avatar_r2.delete_user_avatar_objects(settings, uid)
            == 0
        )

    asyncio.run(seq())


def test_delete_account_with_ranking_and_avatar_cleans_all(monkeypatch):
    r2 = _FakeR2().install(monkeypatch)
    settings = _Settings()
    w = World()
    user = register_user(w, "xoa-ranking@x.co")
    other = register_user(w, "giu-lai@x.co")
    _ranking_rows(w, user.id)
    _ranking_rows(w, other.id)
    user.avatar_url = f"https://pub.example/avatars/{user.id}/2.webp"
    run(w.users.update(user))
    r2.objects[f"avatars/{user.id}/1.webp"] = b"old"
    r2.objects[f"avatars/{user.id}/2.webp"] = b"cur"
    r2.objects[f"avatars/{other.id}/1.webp"] = b"other"

    async def cleanup(db_user):
        await avatar_r2.delete_user_avatar_objects(
            settings, db_user.id, avatar_url=db_user.avatar_url
        )

    run(
        w.auth.delete_own_account(
            user_id=user.id, password=PASSWORD, avatar_cleanup=cleanup
        )
    )

    assert (
        run(
            w.users.get_by_id(
                user.id, include_deleted=True, include_inactive=True
            )
        )
        is None
    )
    assert [
        e for e in w.store.table(RankingEvent).values()
        if e.user_id == user.id
    ] == []
    assert [
        m for m in w.store.table(RankingLeagueMember).values()
        if m.user_id == user.id
    ] == []
    # Người khác: điểm + ảnh còn nguyên.
    assert len(w.store.table(RankingEvent)) == 1
    assert len(w.store.table(RankingLeagueMember)) == 1
    assert set(r2.objects) == {f"avatars/{other.id}/1.webp"}


def test_delete_account_wrong_password_keeps_avatar_and_ranking(
    monkeypatch,
):
    r2 = _FakeR2().install(monkeypatch)
    settings = _Settings()
    w = World()
    user = register_user(w, "sai-mat-khau@x.co")
    _ranking_rows(w, user.id)
    r2.objects[f"avatars/{user.id}/1.webp"] = b"cur"
    called = []

    async def cleanup(db_user):
        called.append(db_user.id)
        await avatar_r2.delete_user_avatar_objects(settings, db_user.id)

    with pytest.raises(AuthenticationError):
        run(
            w.auth.delete_own_account(
                user_id=user.id,
                password="sai-mat-khau-123",
                avatar_cleanup=cleanup,
            )
        )
    assert called == []
    assert set(r2.objects) == {f"avatars/{user.id}/1.webp"}
    assert len(w.store.table(RankingEvent)) == 1
    assert run(w.users.get_by_id(user.id)) is not None


def test_privacy_policy_matches_ranking_chatbot_r2_audit():
    from pathlib import Path

    html = Path(
        "frontend/src/content/privacy-policy/index.html"
    ).read_text(encoding="utf-8")
    for needle in (
        "Phiên bản 1.1",
        "bảng xếp hạng",
        "công khai",
        "Cloudflare R2",
        "chatbot",
        "không qua và không lưu trên máy chủ Marubatsu",
        "mặc định",
        "90 ngày",
        "điểm xếp hạng và ảnh đại diện",
    ):
        assert needle in html, needle
    from app.services.auth import CURRENT_POLICY_VERSION

    assert CURRENT_POLICY_VERSION == "1.1"
    auth_js = Path("frontend/assets/auth.js").read_text(
        encoding="utf-8"
    )
    assert "var POLICY_VERSION = '1.1';" in auth_js
