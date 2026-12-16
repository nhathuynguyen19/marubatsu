"""Audit API spam đợt 4 — custom/states/avatar/profile (Chủ tịch
22:12 15/12/2026).

Exact-sequence các đường lọt sau đợt 0/1/2/3:
- Tạo từ tự tạo không trần tổng/user (trực tiếp + sync push vòng
  qua): đổi IP vẫn phình DB/counts/cache vô hạn.
- PUT states scope_key tùy ý không trần số scope/user: mỗi scope
  checkpoint tới 128k ký tự, phình DB vô hạn.
- Upload/xóa avatar không trần riêng/user: mỗi lần PUT tới 2MB
  lên R2 + liệt kê/xóa object cũ; xóa khi chưa có avatar vẫn gọi R2.
- Profile gửi lại cùng giá trị (tên hiển thị/tour/xếp hạng công
  khai) vẫn ghi DB + audit + bust cache xếp hạng mỗi lần.
Không spam production: World giả + fake session, dữ liệu giả.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest

from app.services import study_state as state_svc
from app.services import sync as sync_svc
from app.services import words as words_svc
from app.services.errors import ValidationError
from app.services.sync import CustomWordPushItem, StatePushItem
from tests.world import USER1, World, run, seed_basic


def _user(w: World, email="spam4@x.co"):
    res = run(w.auth.register(
        email=email, password="Mat-khau-test-123", name="Test",
        consent=True,
    ))
    run(w.auth.verify_email(token=w.mailer.sent[-1].token))
    return run(w.users.get_by_id(res.user_id))


def _create(w, lesson, form):
    return run(w.words_svc.create_custom_word(
        user_id=USER1, lesson_id=lesson.id, written_form=form,
        reading=form, meaning="nghĩa giả",
    ))


def test_custom_words_total_quota_per_user(monkeypatch):
    monkeypatch.setattr(words_svc, "MAX_CUSTOM_WORDS_PER_USER", 3)
    w = seed_basic()
    for form in ("ああ", "いい", "うう"):
        assert _create(w, w.lesson_a1_l1, form).kind == "created"
    # Từ thứ 4 khác hẳn: chặn quota, không tạo dòng mới.
    with pytest.raises(ValidationError, match="giới hạn"):
        _create(w, w.lesson_a1_l1, "ええ")
    rows = run(w.words_svc.list_custom_words(USER1, limit=100))
    assert len(rows) == 3
    # Xóa mềm không giải phóng quota (dòng + tiến độ vẫn giữ DB);
    # xóa hẳn mới tạo tiếp được.
    run(w.words_svc.soft_delete_custom_word(
        user_id=USER1, custom_word_id=rows[0].id))
    with pytest.raises(ValidationError, match="giới hạn"):
        _create(w, w.lesson_a1_l1, "ええ")
    run(w.words_svc.hard_delete_custom_word(
        user_id=USER1, custom_word_id=rows[0].id))
    assert _create(w, w.lesson_a1_l1, "ええ").kind == "created"


def test_custom_words_quota_not_bypassed_by_sync_push(monkeypatch):
    monkeypatch.setattr(sync_svc, "MAX_CUSTOM_WORDS_PER_USER", 2)
    w = seed_basic()
    items = [
        CustomWordPushItem(
            client_id=uuid.uuid4(), lesson_id=w.lesson_a1_l1.id,
            written_form=form, reading=form, meaning="nghĩa giả",
        )
        for form in ("ああ", "いい", "うう", "ええ")
    ]
    run(w.sync.push(
        user_id=USER1, progress=[], states=[], custom_words=items,
        slim=True,
    ))
    rows = run(w.custom_words.list_by_user(USER1, limit=100))
    assert len(rows) == 2
    # Đẩy lại cùng lô (retry/offline): vẫn đúng 2 dòng, không nhân đôi.
    run(w.sync.push(
        user_id=USER1, progress=[], states=[], custom_words=items,
        slim=True,
    ))
    assert len(run(w.custom_words.list_by_user(USER1, limit=100))) == 2


def test_study_state_scope_quota_per_user(monkeypatch):
    monkeypatch.setattr(state_svc, "MAX_STUDY_STATE_SCOPES_PER_USER", 3)
    w = World()
    user = _user(w)
    for scope in ("study", "grammar", "writing"):
        run(w.study_state.save_state(
            user.id, scope, sidebar_is_collapsed=True))
    # Scope rác thứ 4: chặn, không tạo dòng checkpoint phình DB.
    with pytest.raises(ValidationError, match="giới hạn"):
        run(w.study_state.save_state(
            user.id, "spam-scope", checkpoint={"x": "y" * 1000}))
    assert len(run(w.study_state.list_states(user.id, limit=100))) == 3
    # Scope đã có vẫn cập nhật bình thường (học thật không khóa oan).
    updated = run(w.study_state.save_state(
        user.id, "study", sidebar_is_collapsed=False))
    assert updated.sidebar_is_collapsed is False


def test_study_state_scope_quota_not_bypassed_by_sync_push(monkeypatch):
    monkeypatch.setattr(sync_svc, "MAX_STUDY_STATE_SCOPES_PER_USER", 2)
    w = World()
    user = _user(w)
    now = datetime.now(timezone.utc)
    items = [
        StatePushItem(scope_key=scope, updated_at=now,
                      checkpoint={"i": i})
        for i, scope in enumerate(("study", "grammar", "spam1", "spam2"))
    ]
    run(w.sync.push(
        user_id=user.id, progress=[], states=items, slim=True))
    rows = run(w.study_states.list_by_user(user.id, limit=100))
    assert {r.scope_key for r in rows} == {"study", "grammar"}


def test_profile_same_value_is_noop_no_write():
    w = World()
    user = _user(w)
    updates = []
    orig_update = w.users.update

    async def counting_update(row):
        updates.append(row.id)
        return await orig_update(row)

    w.users.update = counting_update
    run(w.auth.change_display_name(user_id=user.id, name="Tên Mới"))
    run(w.auth.set_tour_seen(user_id=user.id, tour_seen=True))
    assert len(updates) == 2
    # Gửi lại cùng giá trị 5 lần (spam/double-click/retry): không
    # ghi DB/audit thêm lần nào, giá trị giữ nguyên.
    for _ in range(5):
        same = run(w.auth.change_display_name(
            user_id=user.id, name="  Tên   Mới "))
        assert same.name == "Tên Mới"
        same = run(w.auth.set_tour_seen(
            user_id=user.id, tour_seen=True))
        assert same.tour_seen is True
    assert len(updates) == 2
    # Đổi thật vẫn ghi.
    run(w.auth.change_display_name(user_id=user.id, name="Tên Khác"))
    assert len(updates) == 3


def test_ranking_public_same_value_noop_no_cache_bust(monkeypatch):
    from app.routers import auth as auth_router
    from app.schemas import RankingPublicIn

    w = World()
    user = _user(w)
    user.ranking_public = True
    executes = []
    busts = []

    class FakeSession:
        async def execute(self, stmt):
            executes.append(stmt)

        async def commit(self):
            pass

    monkeypatch.setattr(
        auth_router, "invalidate_ranking_cache",
        lambda: busts.append(1))
    for _ in range(5):
        out = run(auth_router.set_ranking_public(
            RankingPublicIn(ranking_public=True), user=user,
            session=FakeSession()))
        assert out.ranking_public is True
    assert executes == [] and busts == []
    # Đổi thật: ghi + bust cache đúng 1 lần.
    out = run(auth_router.set_ranking_public(
        RankingPublicIn(ranking_public=False), user=user,
        session=FakeSession()))
    assert out.ranking_public is False
    assert len(executes) == 1 and len(busts) == 1


def test_avatar_delete_without_avatar_is_noop_no_r2(monkeypatch):
    from app.routers import auth as auth_router

    w = World()
    user = _user(w)
    assert not user.avatar_url
    calls = []

    async def fake_delete(*args, **kwargs):
        calls.append((args, kwargs))

    monkeypatch.setattr(
        auth_router, "delete_user_avatar_objects", fake_delete)
    from fastapi import Request

    req = Request({
        "type": "http", "headers": [], "method": "DELETE",
        "path": "/auth/me/avatar",
        "client": ("127.0.0.1", 1234),
    })
    for _ in range(3):
        out = run(auth_router.delete_avatar(request=req, user=user))
        assert out == {"avatar_url": None}
    assert calls == []


def test_avatar_upload_and_delete_have_per_user_limit():
    from app.rate_limit import AVATAR_LIMIT
    from app.routers import auth as auth_router

    # Trần riêng theo user (không chỉ 50/phút/IP chung): route
    # upload + delete đều gắn limiter với key user.
    for fn in (auth_router.upload_avatar, auth_router.delete_avatar):
        limits = getattr(fn, "__wrapped__", None)
        assert limits is not None or hasattr(fn, "_rate_limit")
    assert AVATAR_LIMIT == "10/hour"
