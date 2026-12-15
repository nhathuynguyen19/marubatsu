"""Regression exact-sequence cho role Manager (packet 15/12/2026).

Chạy trên Postgres thật (pgserver) + ``alembic upgrade head`` như
``test_chatbot_prompt_admin.py``. Mỗi test reset/seed lại dữ liệu tối
thiểu, tự ký JWT bằng secret test và gọi API qua ``TestClient(app)``
không dùng context manager để không chạy lifespan preload cache;
``get_session`` được override sang session factory của pgserver.
Engine dùng NullPool để asyncpg không giữ connection qua event loop
khác nhau của TestClient/asyncio.run trong helper DB.

Giả định contract ngoài phần điều phối viên đã chốt trong task:
- create trả 200 hoặc 201; lỗi validation 400/422, xung đột nền/
  optimistic locking 409, sai mã 2FA là 4xx.
- GET list có thể trả list trực tiếp hoặc ``{items: [...]}``;
  ``counts`` của nháp là mapping trạng thái -> số mục.
- PATCH nháp partial chỉ gửi các mục changes_requested/conflict;
  server giữ nguyên lịch sử mục approved/rejected còn lại.
- Recovery code dùng cho step-up được tính là step-up thật cho
  thao tác nhạy cảm; token máy tin cậy cũ chỉ bị coi là dùng lại
  sau cửa sổ chuyển đổi ngắn (test đẩy ``previous_valid_until``
  về quá khứ nếu cột đó tồn tại).
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import json
import os
import struct
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

ROOT = Path(__file__).resolve().parents[1]
TEST_SECRET = "manager-exact-sequence-secret-123456"
TEST_TOTP_KEY = "manager-exact-sequence-totp-key-123456"
MGMT_COOKIE = "marubatsu_management_session"
TRUSTED_COOKIE = "marubatsu_trusted_device"


# ---------------------------------------------------------------------------
# Fixture Postgres thật + seed tối thiểu
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def manager_pg_uri():
    pgserver = pytest.importorskip("pgserver")
    tmp = tempfile.mkdtemp(prefix="marubatsu-manager-role-")
    server = pgserver.get_server(tmp, cleanup_mode="delete")
    async_uri = server.get_uri().replace(
        "postgresql://", "postgresql+asyncpg://", 1
    )

    env_keys = ("DATABASE_URL", "SECRET_KEY", "TOTP_ENCRYPTION_KEY")
    old_env = {key: os.environ.get(key) for key in env_keys}
    os.environ["DATABASE_URL"] = async_uri
    os.environ["SECRET_KEY"] = TEST_SECRET
    os.environ["TOTP_ENCRYPTION_KEY"] = TEST_TOTP_KEY

    from app.config import settings

    old_settings = {
        "database_url": settings.database_url,
        "secret_key": settings.secret_key,
        "totp_encryption_key": getattr(
            settings, "totp_encryption_key", None
        ),
    }
    settings.database_url = async_uri
    settings.secret_key = TEST_SECRET
    if hasattr(settings, "totp_encryption_key"):
        settings.totp_encryption_key = TEST_TOTP_KEY

    try:
        from alembic import command
        from alembic.config import Config

        config = Config(str(ROOT / "alembic.ini"))
        config.set_main_option("script_location", str(ROOT / "alembic"))
        command.upgrade(config, "head")
        yield async_uri
    finally:
        settings.database_url = old_settings["database_url"]
        settings.secret_key = old_settings["secret_key"]
        if hasattr(settings, "totp_encryption_key"):
            settings.totp_encryption_key = old_settings[
                "totp_encryption_key"
            ]
        for key, value in old_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        server.cleanup()


@dataclass
class Actor:
    key: str
    id: uuid.UUID
    email: str
    username: str
    name: str
    role: str
    token: str = ""


@dataclass
class ActorState:
    actor: Actor
    cookies: dict[str, str] = field(default_factory=dict)
    secret: str | None = None
    recovery_codes: list[str] = field(default_factory=list)
    enrolled: bool = False
    management_ready: bool = False


async def _reset_and_seed(factory):
    actors = {
        "admin1": Actor(
            "admin1", uuid.uuid4(), "admin1.private@example.test",
            "admin_one", "Admin Một", "admin",
        ),
        "admin2": Actor(
            "admin2", uuid.uuid4(), "admin2.private@example.test",
            "admin_two", "Admin Hai", "admin",
        ),
        "manager1": Actor(
            "manager1", uuid.uuid4(), "manager1.private@example.test",
            "manager_one", "Manager Một", "manager",
        ),
        "manager2": Actor(
            "manager2", uuid.uuid4(), "manager2.private@example.test",
            "manager_two", "Manager Hai", "manager",
        ),
        "learner": Actor(
            "learner", uuid.uuid4(), "learner.private@example.test",
            "learner_one", "Người Học Một", "user",
        ),
        "candidate": Actor(
            "candidate", uuid.uuid4(), "candidate.private@example.test",
            "candidate_one", "Ứng Viên Một", "user",
        ),
    }
    ids = {
        "course": uuid.uuid4(),
        "lesson1": uuid.uuid4(),
        "lesson2": uuid.uuid4(),
        "word_update": uuid.uuid4(),
        "word_delete": uuid.uuid4(),
        "word_restore": uuid.uuid4(),
        "word_conflict": uuid.uuid4(),
        "word_direct": uuid.uuid4(),
        "word_partial_a": uuid.uuid4(),
        "word_partial_b": uuid.uuid4(),
        "word_partial_d": uuid.uuid4(),
        "word_dependency_child": uuid.uuid4(),
        "grammar_existing": f"g-{uuid.uuid4()}",
        "grammar_deleted": f"g-{uuid.uuid4()}",
        "foundation_existing": uuid.uuid4(),
        "foundation_deleted": uuid.uuid4(),
        "kanji_existing": uuid.uuid4(),
        "kanji_deleted": uuid.uuid4(),
        "feedback_anonymous": uuid.uuid4(),
        "feedback_logged": uuid.uuid4(),
    }

    async with factory() as session:
        tables = (
            await session.execute(
                text(
                    "SELECT tablename FROM pg_tables "
                    "WHERE schemaname='public' "
                    "AND tablename <> 'alembic_version' "
                    "ORDER BY tablename"
                )
            )
        ).scalars().all()
        await session.execute(
            text(
                "SELECT set_config('app.audit_maintenance','on',true)"
            )
        )
        if tables:
            quoted = ", ".join(
                '"' + table.replace('"', '""') + '"' for table in tables
            )
            await session.execute(
                text(f"TRUNCATE {quoted} RESTART IDENTITY CASCADE")
            )

        for actor in actors.values():
            await session.execute(
                text(
                    "INSERT INTO users "
                    "(id,email,username,password_hash,role,name) "
                    "VALUES (:id,:email,:username,:password_hash,"
                    ":role,:name)"
                ),
                {
                    "id": actor.id,
                    "email": actor.email,
                    "username": actor.username,
                    "password_hash": "x" * 60,
                    "role": actor.role,
                    "name": actor.name,
                },
            )

        await session.execute(
            text(
                "INSERT INTO courses (id,code,name) "
                "VALUES (:id,'MGR1','Khóa Manager Test')"
            ),
            {"id": ids["course"]},
        )
        for key, number, book in (
            ("lesson1", 1, "Katsudoo"),
            ("lesson2", 2, "Rikai"),
        ):
            await session.execute(
                text(
                    "INSERT INTO lessons "
                    "(id,course_id,name,lesson_number,book_type) "
                    "VALUES (:id,:course_id,:name,:number,:book)"
                ),
                {
                    "id": ids[key],
                    "course_id": ids["course"],
                    "name": f"Bài {number}",
                    "number": number,
                    "book": book,
                },
            )

        words = [
            ("word_update", "猫", "ねこ", "mèo cũ", False),
            ("word_delete", "犬", "いぬ", "chó cũ", False),
            ("word_restore", "鳥", "とり", "chim cũ", True),
            ("word_conflict", "魚", "さかな", "cá cũ", False),
            ("word_direct", "山", "やま", "núi cũ", False),
            ("word_partial_a", "川", "かわ", "sông cũ", False),
            ("word_partial_b", "森", "もり", "rừng cũ", False),
            ("word_partial_d", "空", "そら", "trời cũ", False),
            ("word_dependency_child", "橋", "はし", "cầu cũ", False),
        ]
        for key, written, reading, meaning, deleted in words:
            await session.execute(
                text(
                    "INSERT INTO words "
                    "(id,lesson_id,written_form,reading,meaning,"
                    "is_deleted) VALUES "
                    "(:id,:lesson_id,:written,:reading,:meaning,"
                    ":deleted)"
                ),
                {
                    "id": ids[key],
                    "lesson_id": ids["lesson1"],
                    "written": written,
                    "reading": reading,
                    "meaning": meaning,
                    "deleted": deleted,
                },
            )
            occurrence_lessons = [ids["lesson1"]]
            if key == "word_update":
                occurrence_lessons.append(ids["lesson2"])
            for lesson_id in occurrence_lessons:
                await session.execute(
                    text(
                        "INSERT INTO word_occurrences "
                        "(id,lesson_id,word_id) "
                        "VALUES (:id,:lesson_id,:word_id)"
                    ),
                    {
                        "id": uuid.uuid4(),
                        "lesson_id": lesson_id,
                        "word_id": ids[key],
                    },
                )

        for key, title, deleted in (
            ("grammar_existing", "Mẫu ngữ pháp cũ", False),
            ("grammar_deleted", "Mẫu ngữ pháp đã xóa", True),
        ):
            await session.execute(
                text(
                    "INSERT INTO grammar_points "
                    "(id,lesson_id,course_id,title,pattern,usage,"
                    "examples,meaning_vi,formula,notes,is_deleted) "
                    "VALUES (:id,:lesson_id,:course_id,:title,"
                    "'〜です','Cách dùng cũ',CAST(:examples AS jsonb),"
                    "'Nghĩa cũ','N + です','Ghi chú cũ',:deleted)"
                ),
                {
                    "id": ids[key],
                    "lesson_id": ids["lesson1"],
                    "course_id": ids["course"],
                    "title": title,
                    "examples": json.dumps(
                        ["学生です。"], ensure_ascii=False
                    ),
                    "deleted": deleted,
                },
            )

        for key, topic, slug, deleted in (
            ("foundation_existing", "Nền cũ", "nen-cu", False),
            ("foundation_deleted", "Nền đã xóa", "nen-da-xoa", True),
        ):
            await session.execute(
                text(
                    "INSERT INTO grammar_foundations "
                    "(id,topic,group_name,slug,summary,tags,level,"
                    "content,example,is_deleted) VALUES "
                    "(:id,:topic,'Nhóm test',:slug,'Tóm tắt cũ',"
                    "CAST('[\"test\"]' AS jsonb),'A1',"
                    "'Nội dung nền cũ','Ví dụ cũ',:deleted)"
                ),
                {
                    "id": ids[key],
                    "topic": topic,
                    "slug": slug,
                    "deleted": deleted,
                },
            )

        for key, character, deleted in (
            ("kanji_existing", "水", False),
            ("kanji_deleted", "火", True),
        ):
            await session.execute(
                text(
                    "INSERT INTO kanji "
                    "(id,character,stroke_data,on_reading,"
                    "kun_reading,meaning,han_viet,"
                    "han_viet_meaning,is_deleted) VALUES "
                    "(:id,:character,CAST(:stroke AS jsonb),"
                    "'スイ','みず','nước','THỦY','nước',:deleted)"
                ),
                {
                    "id": ids[key],
                    "character": character,
                    "stroke": json.dumps(
                        {"p": ["M0,0 L10,10"], "m": [[[0, 0], [10, 10]]]}
                    ),
                    "deleted": deleted,
                },
            )

        await session.execute(
            text(
                "INSERT INTO feedbacks "
                "(id,user_id,type,content,page,status) VALUES "
                "(:id,NULL,'bug','Góp ý khách ẩn danh','/study','new')"
            ),
            {"id": ids["feedback_anonymous"]},
        )
        await session.execute(
            text(
                "INSERT INTO feedbacks "
                "(id,user_id,type,content,page,status) VALUES "
                "(:id,:user_id,'question','Góp ý người đã đăng nhập',"
                "'/grammar','new')"
            ),
            {
                "id": ids["feedback_logged"],
                "user_id": actors["learner"].id,
            },
        )
        await session.commit()
    return actors, ids


# ---------------------------------------------------------------------------
# Helper HTTP / DB / TOTP
# ---------------------------------------------------------------------------


def _body(response):
    try:
        return response.json()
    except Exception:
        return {}


def _assert_status(response, expected):
    if isinstance(expected, int):
        expected = (expected,)
    assert response.status_code in expected, (
        f"HTTP {response.status_code}, kỳ vọng {expected}: "
        f"{response.text[:1000]}"
    )
    return response


def _error_code(response):
    body = _body(response)
    if isinstance(body, dict):
        if body.get("code"):
            return body["code"]
        detail = body.get("detail")
        if isinstance(detail, dict):
            return detail.get("code")
        if isinstance(detail, str):
            return detail
    return None


def _assert_step_up_required(response):
    _assert_status(response, 403)
    assert _error_code(response) == "step_up_required", response.text


def _extract_list(body, *keys):
    if isinstance(body, list):
        return body
    if isinstance(body, dict):
        for key in keys or ("items", "results", "data"):
            if isinstance(body.get(key), list):
                return body[key]
    raise AssertionError(f"Không tìm thấy list trong response: {body!r}")


def _assert_no_private(body, actors, *, forbid_user_id=True):
    blob = json.dumps(body, ensure_ascii=False, default=str)
    assert '"email"' not in blob, blob
    if forbid_user_id:
        assert '"user_id"' not in blob, blob
        assert '"owner_id"' not in blob, blob
    for actor in actors.values():
        assert actor.email not in blob, blob


def _totp(secret: str, *, step_offset: int = 0) -> str:
    normalized = secret.strip().upper().replace(" ", "")
    normalized += "=" * (-len(normalized) % 8)
    key = base64.b32decode(normalized)
    step = int(time.time() // 30) + step_offset
    digest = hmac.new(
        key, struct.pack(">Q", step), hashlib.sha1
    ).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


def _wrong_totp(secret: str) -> str:
    valid = {_totp(secret, step_offset=o) for o in (-1, 0, 1)}
    for candidate in ("000000", "111111", "222222", "333333"):
        if candidate not in valid:
            return candidate
    raise AssertionError("Không tạo được mã TOTP sai")


def _set_cookie_values(response):
    headers = response.headers
    if hasattr(headers, "get_list"):
        return headers.get_list("set-cookie")
    value = headers.get("set-cookie")
    return [value] if value else []


def _cookie_from_response(response, name):
    for raw in _set_cookie_values(response):
        first = raw.split(";", 1)[0].strip()
        if first.startswith(name + "="):
            return first.split("=", 1)[1]
    return None


def _assert_cookie_httponly(response, name):
    matches = [
        raw for raw in _set_cookie_values(response)
        if raw.split(";", 1)[0].strip().startswith(name + "=")
    ]
    assert matches, f"Thiếu Set-Cookie {name}: {response.headers}"
    assert "httponly" in matches[-1].lower(), matches[-1]


@dataclass
class Harness:
    client: object
    factory: object
    engine: object
    actors: dict[str, Actor]
    ids: dict[str, object]
    limiter: object
    states: dict[str, ActorState] = field(default_factory=dict)
    secrets: set[str] = field(default_factory=set)
    request_count: int = 0

    # -- HTTP ---------------------------------------------------------
    def request(
        self, method, path, *, actor=None, state=None, cookies=None,
        json_body=None, params=None, headers=None,
    ):
        self.request_count += 1
        if self.request_count % 35 == 1:
            # Global slowapi 50/phút/IP không phải đối tượng của
            # regression này; reset định kỳ để exact-sequence dài
            # không đỏ oan vì TestClient dùng chung một IP.
            self.limiter.reset()
        final_headers = dict(headers or {})
        actor_obj = None
        if state is not None:
            actor_obj = state.actor
            if cookies is None:
                cookies = dict(state.cookies)
        elif isinstance(actor, str):
            actor_obj = self.actors[actor]
        elif actor is not None:
            actor_obj = actor
        if actor_obj is not None:
            final_headers["Authorization"] = f"Bearer {actor_obj.token}"
            self.secrets.add(actor_obj.token)
        if cookies:
            final_headers["Cookie"] = "; ".join(
                f"{name}={value}" for name, value in cookies.items()
                if value
            )
            self.secrets.update(v for v in cookies.values() if v)
        self.client.cookies.clear()
        return self.client.request(
            method, path, json=json_body, params=params,
            headers=final_headers,
        )

    def update_state_cookies(self, state: ActorState, response):
        for raw in _set_cookie_values(response):
            first = raw.split(";", 1)[0].strip()
            if "=" not in first:
                continue
            name, value = first.split("=", 1)
            lowered = raw.lower()
            if not value or "max-age=0" in lowered:
                state.cookies.pop(name, None)
            else:
                state.cookies[name] = value
                self.secrets.add(value)

    def state(self, key: str) -> ActorState:
        if key not in self.states:
            self.states[key] = ActorState(self.actors[key])
        return self.states[key]

    # -- DB -----------------------------------------------------------
    def db_all(self, sql, params=None):
        async def run():
            async with self.factory() as session:
                result = await session.execute(text(sql), params or {})
                return [dict(row) for row in result.mappings().all()]

        return asyncio.run(run())

    def db_one(self, sql, params=None):
        rows = self.db_all(sql, params)
        return rows[0] if rows else None

    def db_scalar(self, sql, params=None):
        row = self.db_one(sql, params)
        return next(iter(row.values())) if row else None

    def db_exec(self, sql, params=None):
        async def run():
            async with self.factory() as session:
                await session.execute(text(sql), params or {})
                await session.commit()

        asyncio.run(run())

    def user_row(self, key_or_id):
        user_id = (
            self.actors[key_or_id].id
            if isinstance(key_or_id, str) and key_or_id in self.actors
            else key_or_id
        )
        return self.db_one(
            "SELECT * FROM users WHERE id=:id", {"id": user_id}
        )

    def role_version(self, key):
        return self.db_scalar(
            "SELECT role_version FROM users WHERE id=:id",
            {"id": self.actors[key].id},
        )

    def word(self, word_id):
        return self.db_one(
            "SELECT * FROM words WHERE id=:id", {"id": word_id}
        )

    def word_by_pair(self, written, reading):
        return self.db_one(
            "SELECT * FROM words WHERE written_form=:written "
            "AND reading=:reading",
            {"written": written, "reading": reading},
        )

    def occurrence_lesson_ids(self, word_id):
        rows = self.db_all(
            "SELECT lesson_id FROM word_occurrences "
            "WHERE word_id=:id ORDER BY lesson_id",
            {"id": word_id},
        )
        return {str(row["lesson_id"]) for row in rows}

    def grammar_by_title(self, title):
        return self.db_one(
            "SELECT * FROM grammar_points WHERE title=:title",
            {"title": title},
        )

    def foundation_by_slug(self, slug):
        return self.db_one(
            "SELECT * FROM grammar_foundations WHERE slug=:slug",
            {"slug": slug},
        )

    def kanji_by_character(self, character):
        return self.db_one(
            "SELECT * FROM kanji WHERE character=:character",
            {"character": character},
        )

    def feedback(self, feedback_id):
        return self.db_one(
            "SELECT * FROM feedbacks WHERE id=:id",
            {"id": feedback_id},
        )

    # -- 2FA / phiên quản lý -----------------------------------------
    def totp_status(self, state: ActorState):
        response = self.request(
            "GET", "/manager/2fa/status", state=state
        )
        _assert_status(response, 200)
        return _body(response)

    @staticmethod
    def totp_enabled(body) -> bool:
        if isinstance(body, dict):
            for key in ("enabled", "is_enabled", "configured"):
                if isinstance(body.get(key), bool):
                    return body[key]
            return body.get("status") in ("enabled", "active", "on")
        return False

    def enroll(self, key: str, *, wrong_first=False) -> ActorState:
        state = self.state(key)
        assert self.totp_enabled(self.totp_status(state)) is False
        response = self.request(
            "POST", "/manager/2fa/enroll/start", state=state,
            json_body={},
        )
        _assert_status(response, (200, 201))
        body = _body(response)
        assert body.get("secret"), body
        assert str(body.get("otpauth_url", "")).startswith(
            "otpauth://totp/"
        ), body
        state.secret = body["secret"]
        self.secrets.add(state.secret)

        if wrong_first:
            wrong = self.request(
                "POST", "/manager/2fa/enroll/confirm", state=state,
                json_body={"code": _wrong_totp(state.secret)},
            )
            _assert_status(wrong, (400, 401, 403, 422))
            assert self.totp_enabled(self.totp_status(state)) is False

        confirm_code = _totp(state.secret)
        response = self.request(
            "POST", "/manager/2fa/enroll/confirm", state=state,
            json_body={"code": confirm_code},
        )
        _assert_status(response, (200, 201))
        body = _body(response)
        codes = body.get("recovery_codes")
        assert isinstance(codes, list) and len(codes) >= 4, body
        assert len(set(codes)) == len(codes), body
        state.recovery_codes = list(codes)
        state.enrolled = True
        self.secrets.update(codes)
        status = self.totp_status(state)
        assert self.totp_enabled(status) is True
        status_blob = json.dumps(status, ensure_ascii=False)
        assert state.secret not in status_blob
        assert all(code not in status_blob for code in codes)
        state._enrollment_code = confirm_code  # type: ignore[attr-defined]
        return state

    def step_up(
        self, state: ActorState, *, code=None, remember=False,
        label=None, expected=(200, 201), cookies=None,
    ):
        if code is None:
            assert state.recovery_codes, "Hết recovery code cho test"
            code = state.recovery_codes.pop(0)
        self.secrets.add(code)
        response = self.request(
            "POST", "/manager/session/step-up", state=state,
            cookies=cookies,
            json_body={
                "code": code,
                "remember_device": remember,
                "device_label": label,
            },
        )
        _assert_status(response, expected)
        if response.status_code in (200, 201):
            _assert_cookie_httponly(response, MGMT_COOKIE)
            if remember:
                _assert_cookie_httponly(response, TRUSTED_COOKIE)
            self.update_state_cookies(state, response)
            assert state.cookies.get(MGMT_COOKIE), response.headers
            if remember:
                assert state.cookies.get(TRUSTED_COOKIE)
            state.management_ready = True
        return response

    def ensure_management(self, key: str) -> ActorState:
        state = self.state(key)
        if state.management_ready and state.cookies.get(MGMT_COOKIE):
            return state
        if not state.enrolled:
            self.enroll(key)
        self.step_up(state)
        return state

    def age_last_step_up(self, key: str):
        columns = self.db_all(
            "SELECT table_name,column_name FROM "
            "information_schema.columns WHERE table_schema='public' "
            "AND column_name IN "
            "('last_step_up_at','user_id','revoked_at')"
        )
        tables = {}
        for row in columns:
            tables.setdefault(row["table_name"], set()).add(
                row["column_name"]
            )
        candidates = [
            name for name, cols in tables.items()
            if "last_step_up_at" in cols and "user_id" in cols
        ]
        assert candidates, "Không có bảng/cột last_step_up_at"
        table = (
            "management_sessions"
            if "management_sessions" in candidates else candidates[0]
        )
        where = "user_id=:user_id"
        if "revoked_at" in tables[table]:
            where += " AND revoked_at IS NULL"
        self.db_exec(
            f'UPDATE "{table}" SET last_step_up_at = '
            f"now() - interval '11 minutes' WHERE {where}",
            {"user_id": self.actors[key].id},
        )

    def expire_management_session(self, key: str):
        columns = self.db_all(
            "SELECT table_name,column_name FROM "
            "information_schema.columns WHERE table_schema='public' "
            "AND column_name IN ('last_step_up_at','user_id',"
            "'revoked_at','absolute_expires_at','expires_at',"
            "'idle_expires_at','last_activity_at')"
        )
        tables = {}
        for row in columns:
            tables.setdefault(row["table_name"], set()).add(
                row["column_name"]
            )
        candidates = [
            name for name, cols in tables.items()
            if "last_step_up_at" in cols and "user_id" in cols
        ]
        assert candidates, "Không có bảng phiên quản lý"
        table = (
            "management_sessions"
            if "management_sessions" in candidates else candidates[0]
        )
        expiry_columns = [
            col for col in (
                "absolute_expires_at", "expires_at",
                "idle_expires_at", "last_activity_at",
            ) if col in tables[table]
        ]
        assert expiry_columns, "Phiên quản lý không có cột hết hạn"
        assignments = ", ".join(
            f'"{col}" = now() - interval \'2 hours\''
            for col in expiry_columns
        )
        where = "user_id=:user_id"
        if "revoked_at" in tables[table]:
            where += " AND revoked_at IS NULL"
        self.db_exec(
            f'UPDATE "{table}" SET {assignments} WHERE {where}',
            {"user_id": self.actors[key].id},
        )

    # -- Nháp ---------------------------------------------------------
    def create_draft(self, state, title, items, expected=(200, 201)):
        response = self.request(
            "POST", "/manager/drafts", state=state,
            json_body={"title": title, "items": items},
        )
        _assert_status(response, expected)
        return _body(response) if response.status_code in (200, 201) else response

    def get_draft(self, state, draft_id):
        response = self.request(
            "GET", f"/manager/drafts/{draft_id}", state=state
        )
        _assert_status(response, 200)
        draft = _body(response)
        self.assert_draft_shape(draft)
        return draft

    def list_drafts(self, state):
        response = self.request("GET", "/manager/drafts", state=state)
        _assert_status(response, 200)
        drafts = _extract_list(
            _body(response), "items", "drafts", "results", "data"
        )
        _assert_no_private(drafts, self.actors)
        return drafts

    def assert_draft_shape(self, draft):
        assert isinstance(draft, dict), draft
        for key in ("id", "owner_display_name", "status", "counts", "items"):
            assert key in draft, draft
        assert isinstance(draft["items"], list), draft
        assert isinstance(draft["counts"], dict), draft
        known_statuses = {
            "draft", "pending_review", "changes_requested",
            "approved_applied", "rejected", "cancelled", "expired",
            "conflict",
        }
        counted = sum(
            value for key, value in draft["counts"].items()
            if key in known_statuses
        )
        assert counted == len(draft["items"]), draft
        if "total" in draft["counts"]:
            assert draft["counts"]["total"] == len(draft["items"])
        _assert_no_private(draft, self.actors)
        for item in draft["items"]:
            for key in (
                "id", "content_type", "operation", "target_id",
                "payload", "status", "base_hash", "diff", "warnings",
                "review_reason", "applied_target_id",
            ):
                assert key in item, item
            assert isinstance(item["warnings"], list), item

    @staticmethod
    def find_item(draft, *, content_type=None, operation=None,
                  target_id=None, payload_marker=None):
        for item in draft["items"]:
            if content_type and item["content_type"] != content_type:
                continue
            if operation and item["operation"] != operation:
                continue
            if target_id is not None and str(item["target_id"]) != str(target_id):
                continue
            if payload_marker:
                payload = item.get("payload") or {}
                if any(payload.get(k) != v for k, v in payload_marker.items()):
                    continue
            return item
        raise AssertionError(f"Không thấy item trong draft: {draft!r}")

    def draft_action(self, state, draft_id, action, expected=(200, 201)):
        response = self.request(
            "POST", f"/manager/drafts/{draft_id}/{action}", state=state,
            json_body={},
        )
        _assert_status(response, expected)
        return response

    def review_item(
        self, state, draft_id, item_id, action, *,
        reason="Lý do kiểm thử", expected=(200, 201),
    ):
        response = self.request(
            "POST",
            f"/manager/drafts/{draft_id}/items/{item_id}/{action}",
            state=state, json_body={"reason": reason},
        )
        _assert_status(response, expected)
        return response

    def notifications(self, state):
        response = self.request(
            "GET", "/manager/notifications", state=state
        )
        _assert_status(response, 200)
        items = _extract_list(
            _body(response), "items", "notifications", "results", "data"
        )
        _assert_no_private(items, self.actors, forbid_user_id=False)
        return items


@pytest.fixture()
def h(manager_pg_uri):
    engine = create_async_engine(
        manager_pg_uri,
        poolclass=NullPool,
        connect_args={"statement_cache_size": 0},
    )
    factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        actors, ids = asyncio.run(_reset_and_seed(factory))

        from fastapi.testclient import TestClient

        from app.db import get_session
        from app.main import app
        from app.rate_limit import limiter
        from app.services import user_cache
        from app.services.auth import create_access_token
        from app.services.catalog_cache import CatalogCache

        async def override_get_session():
            async with factory() as session:
                yield session

        sentinel = object()
        previous_override = app.dependency_overrides.get(
            get_session, sentinel
        )
        previous_cache = app.state.catalog_cache
        app.dependency_overrides[get_session] = override_get_session
        app.state.catalog_cache = CatalogCache()
        user_cache.clear()
        limiter.reset()

        # Không context manager: không chạy lifespan preload bằng
        # AsyncSessionLocal production/dev; cache rỗng tự fallback DB.
        client = TestClient(app, raise_server_exceptions=False)
        harness = Harness(
            client=client, factory=factory, engine=engine,
            actors=actors, ids=ids, limiter=limiter,
        )
        expires = datetime.now(timezone.utc) + timedelta(hours=2)
        for actor in actors.values():
            actor.token = create_access_token(
                user_id=actor.id, role=actor.role,
                secret_key=TEST_SECRET, expires_at=expires,
            )
            harness.secrets.add(actor.token)
        try:
            yield harness
        finally:
            client.close()
            if previous_override is sentinel:
                app.dependency_overrides.pop(get_session, None)
            else:
                app.dependency_overrides[get_session] = previous_override
            app.state.catalog_cache = previous_cache
            user_cache.clear()
            limiter.reset()
    finally:
        asyncio.run(engine.dispose())


# ---------------------------------------------------------------------------
# Payload builders
# ---------------------------------------------------------------------------


def vocab_create(h, written, reading, meaning, *, occurrences=None):
    return {
        "lesson_id": str(h.ids["lesson1"]),
        "written_form": written,
        "reading": reading,
        "meaning": meaning,
        "occurrence_lesson_ids": [
            str(x) for x in (occurrences or [h.ids["lesson1"]])
        ],
    }


def vocab_update(h, written, reading, meaning, *, occurrences=None):
    return {
        "written_form": written,
        "reading": reading,
        "meaning": meaning,
        "occurrence_lesson_ids": [
            str(x) for x in (occurrences or [h.ids["lesson1"]])
        ],
    }


def grammar_create(h, title):
    return {
        "lesson_id": str(h.ids["lesson1"]),
        "course_id": str(h.ids["course"]),
        "title": title,
        "pattern": "〜たいです",
        "usage": "Diễn tả mong muốn làm việc gì.",
        "examples": ["水を飲みたいです。"],
        "meaning_vi": "muốn làm",
        "formula": "V-たい + です",
        "notes": "Ghi chú kiểm thử",
        "sort_order": 10,
        "search_keywords": "mong muon",
        "tags": ["test"],
        "examples_list": [{
            "sentence_jp": "水を飲みたいです。",
            "reading": "みずをのみたいです。",
            "meaning_vi": "Tôi muốn uống nước.",
            "sort_order": 0,
        }],
        "relation_ids": [],
        "foundation_ids": [],
    }


def foundation_create(topic, slug):
    return {
        "topic": topic,
        "content": "Nội dung kiến thức nền kiểm thử.",
        "example": "Ví dụ kiểm thử.",
        "group_name": "Nhóm test",
        "slug": slug,
        "summary": "Tóm tắt kiểm thử.",
        "tags": ["test"],
        "level": "A1",
        "sort_order": 10,
        "search_keywords": "kiem thu",
    }


def kanji_create(character, meaning="nghĩa kiểm thử"):
    return {
        "character": character,
        "on_reading": "オン",
        "kun_reading": "くん",
        "meaning": meaning,
        "han_viet": "ÂM",
        "han_viet_meaning": "nghĩa Hán Việt kiểm thử",
        "stroke_data": {
            "p": ["M10,10 L90,90"],
            "m": [[[10, 10], [90, 90]]],
        },
        "stroke_source": "KanjiVG",
        "stroke_license": "CC BY-SA 3.0",
    }


def draft_item(content_type, operation, payload=None, target_id=None,
               depends_on_item_index=None):
    item = {
        "content_type": content_type,
        "operation": operation,
        "target_id": str(target_id) if target_id is not None else None,
        "payload": payload or {},
    }
    if depends_on_item_index is not None:
        item["depends_on_item_index"] = depends_on_item_index
    return item


# ---------------------------------------------------------------------------
# Migration, cổng quản trị và 2FA
# ---------------------------------------------------------------------------


def test_migration_role_manager_and_40_tables(h):
    tables = {
        row["tablename"]
        for row in h.db_all(
            "SELECT tablename FROM pg_tables WHERE schemaname='public' "
            "AND tablename <> 'alembic_version'"
        )
    }
    assert len(tables) == 40, sorted(tables)

    constraints = [
        row["definition"]
        for row in h.db_all(
            "SELECT pg_get_constraintdef(oid) AS definition "
            "FROM pg_constraint WHERE conrelid='users'::regclass "
            "AND contype='c'"
        )
    ]
    assert any(
        "role" in definition and "manager" in definition
        for definition in constraints
    ), constraints
    assert h.user_row("manager1")["role"] == "manager"
    assert h.role_version("manager1") >= 1

    columns = {
        (row["table_name"], row["column_name"])
        for row in h.db_all(
            "SELECT table_name,column_name FROM "
            "information_schema.columns WHERE table_schema='public'"
        )
    }
    assert ("users", "role_version") in columns
    assert ("feedbacks", "reply_visibility") in columns
    assert (
        ("feedbacks", "reply_withdrawn") in columns
        or ("feedbacks", "reply_withdrawn_at") in columns
    )
    assert any(col == "last_step_up_at" for _, col in columns)


def test_learning_without_2fa_and_management_gate_existing_admin(h):
    for key in ("learner", "manager1", "admin1"):
        response = h.request("GET", "/auth/me", actor=key, cookies={})
        _assert_status(response, 200)
        assert _body(response)["role"] == h.actors[key].role
        response = h.request(
            "GET", "/catalog/courses", actor=key, cookies={}
        )
        _assert_status(response, 200)

    manager = h.state("manager1")
    for path in (
        "/manager/drafts", "/manager/feedback",
        "/manager/notifications", "/manager/trusted-devices",
    ):
        _assert_step_up_required(
            h.request("GET", path, state=manager, cookies={})
        )

    admin = h.state("admin1")
    _assert_step_up_required(
        h.request("GET", "/auth/admin/users", state=admin, cookies={})
    )
    _assert_step_up_required(
        h.request(
            "PATCH", f"/kho/words/{h.ids['word_update']}",
            state=admin, cookies={},
            json_body={
                "written_form": "猫", "reading": "ねこ",
                "meaning": "không được đổi",
            },
        )
    )
    assert h.word(h.ids["word_update"])["meaning"] == "mèo cũ"

    manager = h.ensure_management("manager1")
    for method, path, payload in (
        ("GET", "/auth/admin/users", None),
        ("GET", "/admin/chatbot-prompt", None),
        ("GET", "/admin/audit-log", None),
        (
            "PATCH", f"/kho/words/{h.ids['word_update']}",
            {
                "written_form": "猫", "reading": "ねこ",
                "meaning": "manager không được đổi thẳng",
            },
        ),
    ):
        response = h.request(
            method, path, state=manager, json_body=payload
        )
        _assert_status(response, 403)
    assert h.word(h.ids["word_update"])["meaning"] == "mèo cũ"

    admin = h.ensure_management("admin1")
    response = h.request("GET", "/auth/admin/users", state=admin)
    _assert_status(response, 200)
    assert any(
        row.get("email") == h.actors["manager1"].email
        for row in _body(response)
    )
    response = h.request(
        "PATCH", f"/kho/words/{h.ids['word_update']}", state=admin,
        json_body={
            "written_form": "猫", "reading": "ねこ",
            "meaning": "mèo admin sửa",
        },
    )
    _assert_status(response, 200)
    assert h.word(h.ids["word_update"])["meaning"] == "mèo admin sửa"


def test_totp_enrollment_wrong_correct_recovery_replay_and_expiry(h):
    learner = h.state("learner")
    for method, path, payload in (
        ("POST", "/manager/2fa/enroll/start", {}),
        ("POST", "/manager/session/step-up", {"code": "000000"}),
        ("POST", "/manager/session/trusted", {}),
    ):
        _assert_status(
            h.request(method, path, state=learner, json_body=payload),
            403,
        )

    manager = h.enroll("manager1", wrong_first=True)
    enrollment_code = manager._enrollment_code  # type: ignore[attr-defined]

    replay = h.step_up(
        manager, code=enrollment_code, expected=(400, 401, 403, 422)
    )
    assert _cookie_from_response(replay, MGMT_COOKIE) is None

    first_recovery = manager.recovery_codes[0]
    h.step_up(manager, remember=False)
    assert TRUSTED_COOKIE not in manager.cookies
    _assert_status(
        h.request("GET", "/manager/session", state=manager), 200
    )
    _assert_status(
        h.request("GET", "/manager/drafts", state=manager), 200
    )

    old_mgmt = manager.cookies[MGMT_COOKIE]
    response = h.request(
        "DELETE", "/manager/session", state=manager,
        params={"forget_device": "false"},
    )
    _assert_status(response, (200, 204))
    manager.cookies.pop(MGMT_COOKIE, None)
    manager.management_ready = False
    _assert_step_up_required(
        h.request(
            "GET", "/manager/drafts", state=manager,
            cookies={MGMT_COOKIE: old_mgmt},
        )
    )
    _assert_status(
        h.request("GET", "/auth/me", actor="manager1", cookies={}), 200
    )

    h.step_up(manager)
    h.expire_management_session("manager1")
    _assert_step_up_required(
        h.request("GET", "/manager/drafts", state=manager)
    )
    manager.management_ready = False
    h.step_up(manager)

    response = h.request(
        "DELETE", "/manager/session", state=manager,
        params={"forget_device": "false"},
    )
    _assert_status(response, (200, 204))
    manager.cookies.pop(MGMT_COOKIE, None)
    manager.management_ready = False
    h.step_up(
        manager, code=first_recovery,
        expected=(400, 401, 403, 422),
    )


def test_trusted_device_rotation_reuse_logout_forget_and_revoke(h):
    manager = h.enroll("manager1")
    assert len(manager.recovery_codes) >= 4

    h.step_up(manager, remember=True, label="Laptop test")
    trusted_a = manager.cookies[TRUSTED_COOKIE]
    response = h.request(
        "GET", "/manager/trusted-devices", state=manager
    )
    _assert_status(response, 200)
    devices = _extract_list(
        _body(response), "items", "devices", "trusted_devices", "results"
    )
    assert len(devices) == 1, devices
    assert devices[0].get("device_label") == "Laptop test"
    assert devices[0].get("id")
    blob = json.dumps(devices, ensure_ascii=False)
    assert trusted_a not in blob
    assert "token_hash" not in blob and '"token"' not in blob

    response = h.request(
        "DELETE", "/manager/session", state=manager,
        params={"forget_device": "false"},
    )
    _assert_status(response, (200, 204))
    old_mgmt = manager.cookies.pop(MGMT_COOKIE)
    manager.management_ready = False
    _assert_step_up_required(
        h.request(
            "GET", "/manager/session", state=manager,
            cookies={MGMT_COOKIE: old_mgmt},
        )
    )

    response = h.request(
        "POST", "/manager/session/trusted", state=manager,
        cookies={TRUSTED_COOKIE: trusted_a}, json_body={},
    )
    _assert_status(response, (200, 201))
    _assert_cookie_httponly(response, MGMT_COOKIE)
    _assert_cookie_httponly(response, TRUSTED_COOKIE)
    trusted_b = _cookie_from_response(response, TRUSTED_COOKIE)
    assert trusted_b and trusted_b != trusted_a
    h.update_state_cookies(manager, response)
    manager.management_ready = True
    _assert_status(
        h.request("GET", "/manager/drafts", state=manager), 200
    )

    # Nếu implementation có cửa sổ chuyển đổi chống hai tab đua
    # nhau, đưa mốc đó về quá khứ rồi mới coi token cũ là sao chép.
    columns = {
        row["column_name"]
        for row in h.db_all(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema='public' "
            "AND table_name='trusted_devices'"
        )
    }
    if "previous_valid_until" in columns:
        h.db_exec(
            "UPDATE trusted_devices SET previous_valid_until = "
            "now() - interval '1 minute' WHERE user_id=:user_id",
            {"user_id": h.actors["manager1"].id},
        )
    _assert_status(
        h.request(
            "POST", "/manager/session/trusted", state=manager,
            cookies={TRUSTED_COOKIE: trusted_a}, json_body={},
        ),
        403,
    )
    _assert_status(
        h.request(
            "POST", "/manager/session/trusted", state=manager,
            cookies={TRUSTED_COOKIE: trusted_b}, json_body={},
        ),
        403,
    )
    manager.cookies.clear()
    manager.management_ready = False

    # Đăng xuất forget_device hủy đúng máy hiện tại.
    h.step_up(manager, remember=True, label="Phone test")
    trusted_c = manager.cookies[TRUSTED_COOKIE]
    response = h.request(
        "DELETE", "/manager/session", state=manager,
        params={"forget_device": "true"},
    )
    _assert_status(response, (200, 204))
    manager.cookies.clear()
    manager.management_ready = False
    _assert_status(
        h.request(
            "POST", "/manager/session/trusted", state=manager,
            cookies={TRUSTED_COOKIE: trusted_c}, json_body={},
        ),
        403,
    )

    # Thu hồi từng máy.
    h.step_up(manager, remember=True, label="Tablet test")
    trusted_d = manager.cookies[TRUSTED_COOKIE]
    devices = _extract_list(
        _body(h.request(
            "GET", "/manager/trusted-devices", state=manager
        )),
        "items", "devices", "trusted_devices", "results",
    )
    device_id = next(
        d["id"] for d in devices
        if d.get("device_label") == "Tablet test"
    )
    _assert_status(
        h.request(
            "DELETE", f"/manager/trusted-devices/{device_id}",
            state=manager,
        ),
        (200, 204),
    )
    h.request(
        "DELETE", "/manager/session", state=manager,
        params={"forget_device": "false"},
    )
    manager.cookies.clear()
    manager.management_ready = False
    _assert_status(
        h.request(
            "POST", "/manager/session/trusted", state=manager,
            cookies={TRUSTED_COOKIE: trusted_d}, json_body={},
        ),
        403,
    )

    # Thu hồi tất cả.
    h.step_up(manager, remember=True, label="Desktop test")
    trusted_e = manager.cookies[TRUSTED_COOKIE]
    _assert_status(
        h.request(
            "DELETE", "/manager/trusted-devices", state=manager
        ),
        (200, 204),
    )
    devices = _extract_list(
        _body(h.request(
            "GET", "/manager/trusted-devices", state=manager
        )),
        "items", "devices", "trusted_devices", "results",
    )
    assert devices == []
    h.request(
        "DELETE", "/manager/session", state=manager,
        params={"forget_device": "false"},
    )
    manager.cookies.clear()
    manager.management_ready = False
    _assert_status(
        h.request(
            "POST", "/manager/session/trusted", state=manager,
            cookies={TRUSTED_COOKIE: trusted_e}, json_body={},
        ),
        403,
    )


def test_trusted_session_sensitive_action_requires_fresh_step_up(h):
    admin = h.enroll("admin1")
    h.step_up(admin, remember=True, label="Admin laptop")
    trusted = admin.cookies[TRUSTED_COOKIE]
    h.request(
        "DELETE", "/manager/session", state=admin,
        params={"forget_device": "false"},
    )
    admin.cookies.clear()
    admin.management_ready = False

    response = h.request(
        "POST", "/manager/session/trusted", state=admin,
        cookies={TRUSTED_COOKIE: trusted}, json_body={},
    )
    _assert_status(response, (200, 201))
    h.update_state_cookies(admin, response)
    admin.management_ready = True
    _assert_status(
        h.request("GET", "/manager/drafts", state=admin), 200
    )

    h.age_last_step_up("admin1")
    version = h.role_version("candidate")
    _assert_step_up_required(
        h.request(
            "POST",
            f"/manager/roles/{h.actors['candidate'].id}/grant-manager",
            state=admin,
            json_body={
                "reason": "Cấp Manager kiểm thử",
                "confirm": True,
                "expected_role_version": version,
            },
        )
    )
    assert h.user_row("candidate")["role"] == "user"

    h.step_up(admin)
    response = h.request(
        "POST",
        f"/manager/roles/{h.actors['candidate'].id}/grant-manager",
        state=admin,
        json_body={
            "reason": "Cấp Manager kiểm thử",
            "confirm": True,
            "expected_role_version": version,
        },
    )
    _assert_status(response, (200, 201))
    assert h.user_row("candidate")["role"] == "manager"


# ---------------------------------------------------------------------------
# Nháp nội dung
# ---------------------------------------------------------------------------


def test_vocabulary_draft_full_cycle_create_update_soft_delete_restore(h):
    manager = h.ensure_management("manager1")
    admin = h.ensure_management("admin1")

    draft = h.create_draft(
        manager, "Thêm từ vòng đời",
        [draft_item(
            "vocabulary", "create",
            vocab_create(
                h, "電車", "でんしゃ", "tàu điện",
                occurrences=[h.ids["lesson1"], h.ids["lesson2"]],
            ),
        )],
    )
    h.assert_draft_shape(draft)
    assert draft["owner_display_name"] == h.actors["manager1"].name
    assert h.word_by_pair("電車", "でんしゃ") is None
    h.draft_action(manager, draft["id"], "submit")
    assert h.word_by_pair("電車", "でんしゃ") is None
    pending = h.get_draft(admin, draft["id"])
    item = h.find_item(pending, content_type="vocabulary", operation="create")
    assert item["status"] == "pending_review"
    assert item["diff"]
    h.review_item(admin, draft["id"], item["id"], "approve")
    created = h.word_by_pair("電車", "でんしゃ")
    assert created and created["meaning"] == "tàu điện"
    assert h.occurrence_lesson_ids(created["id"]) == {
        str(h.ids["lesson1"]), str(h.ids["lesson2"])
    }
    approved = h.get_draft(manager, draft["id"])
    item = h.find_item(approved, content_type="vocabulary", operation="create")
    assert item["status"] == "approved_applied"
    assert str(item["applied_target_id"]) == str(created["id"])

    draft = h.create_draft(
        manager, "Sửa từ vòng đời",
        [draft_item(
            "vocabulary", "update",
            vocab_update(
                h, "電車", "でんしゃ", "tàu điện mới",
                occurrences=[h.ids["lesson2"]],
            ),
            target_id=created["id"],
        )],
    )
    h.draft_action(manager, draft["id"], "submit")
    assert h.word(created["id"])["meaning"] == "tàu điện"
    pending = h.get_draft(admin, draft["id"])
    item = h.find_item(pending, operation="update", target_id=created["id"])
    assert item["base_hash"] and item["diff"]
    h.review_item(admin, draft["id"], item["id"], "approve")
    assert h.word(created["id"])["meaning"] == "tàu điện mới"
    assert h.occurrence_lesson_ids(created["id"]) == {
        str(h.ids["lesson2"])
    }

    draft = h.create_draft(
        manager, "Xóa mềm từ vòng đời",
        [draft_item(
            "vocabulary", "soft_delete", {}, target_id=created["id"]
        )],
    )
    h.draft_action(manager, draft["id"], "submit")
    assert h.word(created["id"])["is_deleted"] is False
    item = h.find_item(
        h.get_draft(admin, draft["id"]), operation="soft_delete"
    )
    h.review_item(admin, draft["id"], item["id"], "approve")
    assert h.word(created["id"])["is_deleted"] is True

    draft = h.create_draft(
        manager, "Khôi phục từ vòng đời",
        [draft_item(
            "vocabulary", "restore", {}, target_id=created["id"]
        )],
    )
    h.draft_action(manager, draft["id"], "submit")
    assert h.word(created["id"])["is_deleted"] is True
    item = h.find_item(
        h.get_draft(admin, draft["id"]), operation="restore"
    )
    h.review_item(admin, draft["id"], item["id"], "approve")
    assert h.word(created["id"])["is_deleted"] is False


def test_draft_create_approve_all_content_types_before_after(h):
    manager = h.ensure_management("manager1")
    admin = h.ensure_management("admin1")
    items = [
        draft_item(
            "vocabulary", "create",
            vocab_create(h, "飛行機", "ひこうき", "máy bay"),
        ),
        draft_item(
            "grammar", "create", grammar_create(h, "Mẫu muốn làm mới")
        ),
        draft_item(
            "foundation", "create",
            foundation_create("Nền mới", "nen-moi-manager"),
        ),
        draft_item("kanji", "create", kanji_create("森", "rừng")),
    ]
    draft = h.create_draft(manager, "Bốn loại nội dung", items)
    h.draft_action(manager, draft["id"], "submit")

    assert h.word_by_pair("飛行機", "ひこうき") is None
    assert h.grammar_by_title("Mẫu muốn làm mới") is None
    assert h.foundation_by_slug("nen-moi-manager") is None
    assert h.kanji_by_character("森") is None

    pending = h.get_draft(admin, draft["id"])
    assert pending["counts"].get("pending_review") == 4
    for content_type in ("vocabulary", "grammar", "foundation", "kanji"):
        item = h.find_item(
            pending, content_type=content_type, operation="create"
        )
        h.review_item(admin, draft["id"], item["id"], "approve")

    assert h.word_by_pair("飛行機", "ひこうき")["meaning"] == "máy bay"
    grammar = h.grammar_by_title("Mẫu muốn làm mới")
    assert grammar and grammar["course_id"] == h.ids["course"]
    foundation = h.foundation_by_slug("nen-moi-manager")
    assert foundation and foundation["topic"] == "Nền mới"
    kanji = h.kanji_by_character("森")
    assert kanji and kanji["meaning"] == "rừng"
    if "stroke_source" in kanji:
        assert kanji["stroke_source"] == "KanjiVG"
    if "stroke_license" in kanji:
        assert kanji["stroke_license"] == "CC BY-SA 3.0"

    approved = h.get_draft(manager, draft["id"])
    assert approved["counts"].get("approved_applied") == 4
    assert all(
        item["applied_target_id"] for item in approved["items"]
    )


def test_draft_limits_50_51_and_sixth_pending(h):
    manager = h.ensure_management("manager1")
    items_50 = [
        draft_item(
            "vocabulary", "create",
            vocab_create(
                h, f"語彙{i:02d}", f"ごい{i:02d}", f"từ {i}"
            ),
        )
        for i in range(50)
    ]
    draft = h.create_draft(manager, "Đúng 50 mục", items_50)
    assert len(draft["items"]) == 50
    h.draft_action(manager, draft["id"], "submit")

    before_ids = {str(d["id"]) for d in h.list_drafts(manager)}
    response = h.create_draft(
        manager, "51 mục bị chặn",
        items_50 + [draft_item(
            "vocabulary", "create",
            vocab_create(h, "語彙50", "ごい50", "từ 50"),
        )],
        expected=(400, 422),
    )
    assert response.status_code in (400, 422)
    after_ids = {str(d["id"]) for d in h.list_drafts(manager)}
    assert after_ids == before_ids

    pending_ids = [str(draft["id"])]
    for i in range(5):
        extra = h.create_draft(
            manager, f"Nháp chờ thêm {i + 2}",
            [draft_item(
                "vocabulary", "create",
                vocab_create(
                    h, f"追加{i}", f"ついか{i}", f"bổ sung {i}"
                ),
            )],
        )
        h.draft_action(manager, extra["id"], "submit")
        pending_ids.append(str(extra["id"]))
    listed_ids = {str(d["id"]) for d in h.list_drafts(manager)}
    assert len(pending_ids) == 6
    assert set(pending_ids).issubset(listed_ids)


def test_draft_partial_review_conflict_dependency_and_resubmit(h):
    manager = h.ensure_management("manager1")
    admin = h.ensure_management("admin1")

    dependency = h.create_draft(
        manager, "Phụ thuộc cha con",
        [
            draft_item(
                "vocabulary", "create",
                vocab_create(h, "依存", "いぞん", "phụ thuộc"),
            ),
            draft_item(
                "vocabulary", "update",
                vocab_update(h, "橋", "はし", "cầu mới"),
                target_id=h.ids["word_dependency_child"],
                depends_on_item_index=0,
            ),
        ],
    )
    h.draft_action(manager, dependency["id"], "submit")
    pending = h.get_draft(admin, dependency["id"])
    parent = h.find_item(pending, operation="create")
    child = h.find_item(pending, operation="update")
    h.review_item(
        admin, dependency["id"], child["id"], "approve", expected=409
    )
    assert h.word(h.ids["word_dependency_child"])["meaning"] == "cầu cũ"
    h.review_item(admin, dependency["id"], parent["id"], "approve")
    h.review_item(admin, dependency["id"], child["id"], "approve")
    assert h.word(h.ids["word_dependency_child"])["meaning"] == "cầu mới"

    draft = h.create_draft(
        manager, "Duyệt một phần",
        [
            draft_item(
                "vocabulary", "update",
                vocab_update(h, "川", "かわ", "sông mới"),
                target_id=h.ids["word_partial_a"],
            ),
            draft_item(
                "vocabulary", "update",
                vocab_update(h, "森", "もり", "rừng theo nháp"),
                target_id=h.ids["word_partial_b"],
            ),
            draft_item(
                "vocabulary", "create",
                vocab_create(h, "星", "ほし", "ngôi sao"),
            ),
            draft_item(
                "vocabulary", "update",
                vocab_update(h, "空", "そら", "trời theo nháp"),
                target_id=h.ids["word_partial_d"],
            ),
        ],
    )
    h.draft_action(manager, draft["id"], "submit")

    # Admin sửa thẳng làm nền của mục B đổi -> conflict + thông báo.
    response = h.request(
        "PATCH",
        f"/manager/direct/vocabulary/{h.ids['word_partial_b']}",
        state=admin,
        json_body={
            "payload": vocab_update(h, "森", "もり", "rừng admin sửa"),
            "reason": "Admin sửa thẳng gây conflict",
        },
    )
    _assert_status(response, (200, 201))
    assert h.word(h.ids["word_partial_b"])["meaning"] == "rừng admin sửa"
    assert h.notifications(manager)

    pending = h.get_draft(admin, draft["id"])
    item_a = h.find_item(
        pending, operation="update", target_id=h.ids["word_partial_a"]
    )
    item_b = h.find_item(
        pending, operation="update", target_id=h.ids["word_partial_b"]
    )
    item_c = h.find_item(pending, operation="create")
    item_d = h.find_item(
        pending, operation="update", target_id=h.ids["word_partial_d"]
    )
    assert item_b["status"] == "conflict", pending
    h.review_item(
        admin, draft["id"], item_b["id"], "approve", expected=409
    )
    assert h.word(h.ids["word_partial_b"])["meaning"] == "rừng admin sửa"

    h.review_item(admin, draft["id"], item_a["id"], "approve")
    h.review_item(
        admin, draft["id"], item_c["id"], "reject",
        reason="Chưa cần thêm từ này",
    )
    h.review_item(
        admin, draft["id"], item_d["id"], "request-changes",
        reason="Sửa lại nghĩa cho rõ",
    )
    partial = h.get_draft(manager, draft["id"])
    assert partial["counts"].get("approved_applied") == 1
    assert partial["counts"].get("conflict") == 1
    assert partial["counts"].get("rejected") == 1
    assert partial["counts"].get("changes_requested") == 1
    assert h.word(h.ids["word_partial_a"])["meaning"] == "sông mới"
    assert h.word_by_pair("星", "ほし") is None
    assert h.word(h.ids["word_partial_d"])["meaning"] == "trời cũ"

    response = h.request(
        "PATCH", f"/manager/drafts/{draft['id']}", state=manager,
        json_body={
            "title": "Duyệt một phần đã sửa",
            "items": [
                draft_item(
                    "vocabulary", "update",
                    vocab_update(h, "森", "もり", "rừng đã cập nhật"),
                    target_id=h.ids["word_partial_b"],
                ),
                draft_item(
                    "vocabulary", "update",
                    vocab_update(h, "空", "そら", "bầu trời"),
                    target_id=h.ids["word_partial_d"],
                ),
            ],
        },
    )
    _assert_status(response, 200)
    revised = h.get_draft(manager, draft["id"])
    assert len(revised["items"]) == 4, revised
    assert revised["counts"].get("approved_applied") == 1
    assert revised["counts"].get("rejected") == 1
    h.draft_action(manager, draft["id"], "submit")
    pending = h.get_draft(admin, draft["id"])
    for target_id in (h.ids["word_partial_b"], h.ids["word_partial_d"]):
        item = h.find_item(
            pending, operation="update", target_id=target_id
        )
        assert item["status"] == "pending_review"
        h.review_item(admin, draft["id"], item["id"], "approve")
    assert h.word(h.ids["word_partial_b"])["meaning"] == "rừng đã cập nhật"
    assert h.word(h.ids["word_partial_d"])["meaning"] == "bầu trời"
    final = h.get_draft(manager, draft["id"])
    assert final["counts"].get("approved_applied") == 3
    assert final["counts"].get("rejected") == 1


def test_draft_ownership_privacy_and_state_transitions(h):
    manager1 = h.ensure_management("manager1")
    manager2 = h.ensure_management("manager2")
    admin = h.ensure_management("admin1")

    draft = h.create_draft(
        manager1, "Nháp của Manager Một",
        [draft_item(
            "vocabulary", "update",
            vocab_update(h, "猫", "ねこ", "mèo theo nháp"),
            target_id=h.ids["word_update"],
        )],
    )
    h.draft_action(manager1, draft["id"], "submit")

    listed = h.list_drafts(manager2)
    assert any(str(d["id"]) == str(draft["id"]) for d in listed)
    seen = h.get_draft(manager2, draft["id"])
    assert seen["owner_display_name"] == h.actors["manager1"].name
    _assert_no_private(seen, h.actors)
    item = seen["items"][0]

    for method, path, payload in (
        (
            "PATCH", f"/manager/drafts/{draft['id']}",
            {
                "title": "Sửa hộ",
                "items": [draft_item(
                    "vocabulary", "update",
                    vocab_update(h, "猫", "ねこ", "mèo sửa hộ"),
                    target_id=h.ids["word_update"],
                )],
            },
        ),
        ("POST", f"/manager/drafts/{draft['id']}/submit", {}),
        ("POST", f"/manager/drafts/{draft['id']}/withdraw", {}),
        ("POST", f"/manager/drafts/{draft['id']}/cancel", {}),
        (
            "POST",
            f"/manager/drafts/{draft['id']}/items/{item['id']}/approve",
            {"reason": "Tự duyệt hộ"},
        ),
    ):
        _assert_status(
            h.request(method, path, state=manager2, json_body=payload),
            403,
        )
    assert h.get_draft(manager1, draft["id"])["items"][0]["status"] == (
        "pending_review"
    )

    # Chủ nháp cũng không sửa trực tiếp khi đang chờ duyệt.
    _assert_status(
        h.request(
            "PATCH", f"/manager/drafts/{draft['id']}", state=manager1,
            json_body={
                "title": "Sửa khi pending",
                "items": [draft_item(
                    "vocabulary", "update",
                    vocab_update(h, "猫", "ねこ", "mèo sửa lén"),
                    target_id=h.ids["word_update"],
                )],
            },
        ),
        (403, 409),
    )
    h.draft_action(manager1, draft["id"], "withdraw")
    withdrawn = h.get_draft(manager1, draft["id"])
    assert withdrawn["items"][0]["status"] == "draft"

    response = h.request(
        "PATCH", f"/manager/drafts/{draft['id']}", state=manager1,
        json_body={
            "title": "Nháp đã sửa sau withdraw",
            "items": [draft_item(
                "vocabulary", "update",
                vocab_update(h, "猫", "ねこ", "mèo đã sửa"),
                target_id=h.ids["word_update"],
            )],
        },
    )
    _assert_status(response, 200)
    h.draft_action(manager1, draft["id"], "submit")
    assert h.get_draft(admin, draft["id"])["items"][0]["status"] == (
        "pending_review"
    )
    h.draft_action(manager1, draft["id"], "withdraw")
    h.draft_action(manager1, draft["id"], "cancel")
    cancelled = h.get_draft(manager1, draft["id"])
    assert cancelled["items"][0]["status"] == "cancelled"
    assert h.word(h.ids["word_update"])["meaning"] == "mèo cũ"


def test_draft_reject_request_changes_reason_and_no_apply(h):
    manager = h.ensure_management("manager1")
    admin = h.ensure_management("admin1")

    draft = h.create_draft(
        manager, "Nháp bị yêu cầu sửa rồi từ chối",
        [draft_item(
            "vocabulary", "update",
            vocab_update(h, "犬", "いぬ", "chó theo nháp"),
            target_id=h.ids["word_delete"],
        )],
    )
    h.draft_action(manager, draft["id"], "submit")
    item = h.get_draft(admin, draft["id"])["items"][0]
    for action in ("reject", "request-changes"):
        _assert_status(
            h.request(
                "POST",
                f"/manager/drafts/{draft['id']}/items/"
                f"{item['id']}/{action}",
                state=admin, json_body={"reason": "  "},
            ),
            (400, 422),
        )
    h.review_item(
        admin, draft["id"], item["id"], "request-changes",
        reason="Nghĩa chưa chính xác",
    )
    changed = h.get_draft(manager, draft["id"])
    assert changed["items"][0]["status"] == "changes_requested"
    assert changed["items"][0]["review_reason"] == "Nghĩa chưa chính xác"
    assert h.word(h.ids["word_delete"])["meaning"] == "chó cũ"

    response = h.request(
        "PATCH", f"/manager/drafts/{draft['id']}", state=manager,
        json_body={
            "title": "Nháp đã sửa theo góp ý",
            "items": [draft_item(
                "vocabulary", "update",
                vocab_update(h, "犬", "いぬ", "con chó"),
                target_id=h.ids["word_delete"],
            )],
        },
    )
    _assert_status(response, 200)
    h.draft_action(manager, draft["id"], "submit")
    item = h.get_draft(admin, draft["id"])["items"][0]
    h.review_item(
        admin, draft["id"], item["id"], "reject",
        reason="Không áp dụng bản này",
    )
    rejected = h.get_draft(manager, draft["id"])
    assert rejected["items"][0]["status"] == "rejected"
    assert rejected["items"][0]["review_reason"] == "Không áp dụng bản này"
    assert h.word(h.ids["word_delete"])["meaning"] == "chó cũ"


# ---------------------------------------------------------------------------
# Admin sửa thẳng
# ---------------------------------------------------------------------------


def test_admin_direct_all_types_and_manager_forbidden(h):
    manager = h.ensure_management("manager1")
    admin_without_step_up = h.state("admin1")

    direct_creates = [
        ("vocabulary", vocab_create(h, "海", "うみ", "biển")),
        ("grammar", grammar_create(h, "Mẫu Admin tạo thẳng")),
        ("foundation", foundation_create("Nền Admin", "nen-admin")),
        ("kanji", kanji_create("島", "đảo")),
    ]
    for content_type, payload in direct_creates:
        _assert_status(
            h.request(
                "POST", f"/manager/direct/{content_type}",
                state=manager,
                json_body={"payload": payload, "reason": "Manager thử"},
            ),
            403,
        )
    for method, path, payload in (
        (
            "PATCH",
            f"/manager/direct/vocabulary/{h.ids['word_direct']}",
            {
                "payload": vocab_update(h, "山", "やま", "núi manager"),
                "reason": "Manager thử",
            },
        ),
        (
            "POST",
            f"/manager/direct/vocabulary/{h.ids['word_direct']}/soft-delete",
            {"reason": "Manager thử"},
        ),
        (
            "POST",
            f"/manager/direct/vocabulary/{h.ids['word_restore']}/restore",
            {"reason": "Manager thử"},
        ),
    ):
        _assert_status(
            h.request(method, path, state=manager, json_body=payload),
            403,
        )
    assert h.word_by_pair("海", "うみ") is None
    assert h.word(h.ids["word_direct"])["meaning"] == "núi cũ"

    _assert_step_up_required(
        h.request(
            "POST", "/manager/direct/vocabulary",
            state=admin_without_step_up, cookies={},
            json_body={
                "payload": vocab_create(h, "海", "うみ", "biển"),
                "reason": "Admin chưa step-up",
            },
        )
    )
    admin = h.ensure_management("admin1")
    _assert_status(
        h.request(
            "POST", "/manager/direct/vocabulary", state=admin,
            json_body={
                "payload": vocab_create(h, "海", "うみ", "biển"),
                "reason": " ",
            },
        ),
        (400, 422),
    )

    for content_type, payload in direct_creates:
        response = h.request(
            "POST", f"/manager/direct/{content_type}", state=admin,
            json_body={"payload": payload, "reason": "Admin tạo thẳng"},
        )
        _assert_status(response, (200, 201))

    word = h.word_by_pair("海", "うみ")
    grammar = h.grammar_by_title("Mẫu Admin tạo thẳng")
    foundation = h.foundation_by_slug("nen-admin")
    kanji = h.kanji_by_character("島")
    assert word and grammar and foundation and kanji

    updates = [
        (
            "vocabulary", word["id"],
            vocab_update(h, "海", "うみ", "biển mới"),
        ),
        (
            "grammar", grammar["id"],
            {"title": "Mẫu Admin đã sửa", "meaning_vi": "nghĩa mới"},
        ),
        (
            "foundation", foundation["id"],
            {"topic": "Nền Admin đã sửa", "content": "Nội dung mới"},
        ),
        (
            "kanji", kanji["id"],
            {"meaning": "hòn đảo", "on_reading": "トウ"},
        ),
    ]
    for content_type, target_id, payload in updates:
        _assert_status(
            h.request(
                "PATCH", f"/manager/direct/{content_type}/{target_id}",
                state=admin,
                json_body={"payload": payload, "reason": "Admin sửa thẳng"},
            ),
            (200, 201),
        )
    assert h.word(word["id"])["meaning"] == "biển mới"
    assert h.grammar_by_title("Mẫu Admin đã sửa") is not None
    assert h.foundation_by_slug("nen-admin")["topic"] == "Nền Admin đã sửa"
    assert h.kanji_by_character("島")["meaning"] == "hòn đảo"

    targets = [
        ("vocabulary", word["id"]),
        ("grammar", grammar["id"]),
        ("foundation", foundation["id"]),
        ("kanji", kanji["id"]),
    ]
    for content_type, target_id in targets:
        _assert_status(
            h.request(
                "POST",
                f"/manager/direct/{content_type}/{target_id}/soft-delete",
                state=admin, json_body={"reason": "Admin xóa mềm thẳng"},
            ),
            (200, 201),
        )
    assert h.word(word["id"])["is_deleted"] is True
    assert h.db_one(
        "SELECT is_deleted FROM grammar_points WHERE id=:id",
        {"id": grammar["id"]},
    )["is_deleted"] is True
    assert h.foundation_by_slug("nen-admin")["is_deleted"] is True
    assert h.kanji_by_character("島")["is_deleted"] is True

    for content_type, target_id in targets:
        _assert_status(
            h.request(
                "POST",
                f"/manager/direct/{content_type}/{target_id}/restore",
                state=admin, json_body={"reason": "Admin khôi phục thẳng"},
            ),
            (200, 201),
        )
    assert h.word(word["id"])["is_deleted"] is False
    assert h.db_one(
        "SELECT is_deleted FROM grammar_points WHERE id=:id",
        {"id": grammar["id"]},
    )["is_deleted"] is False
    assert h.foundation_by_slug("nen-admin")["is_deleted"] is False
    assert h.kanji_by_character("島")["is_deleted"] is False


# ---------------------------------------------------------------------------
# Góp ý
# ---------------------------------------------------------------------------


def test_feedback_anonymous_internal_logged_sender_privacy_link_status_withdraw(h):
    manager = h.ensure_management("manager1")
    anonymous_id = h.ids["feedback_anonymous"]
    logged_id = h.ids["feedback_logged"]

    response = h.request("GET", "/manager/feedback", state=manager)
    _assert_status(response, 200)
    rows = _extract_list(
        _body(response), "items", "feedback", "results", "data"
    )
    _assert_no_private(rows, h.actors)
    by_id = {str(row["id"]): row for row in rows}
    assert str(anonymous_id) in by_id and str(logged_id) in by_id
    anonymous_row = by_id[str(anonymous_id)]
    assert (
        anonymous_row.get("sender_display_name")
        or anonymous_row.get("anonymous") is True
    ), anonymous_row
    assert (
        by_id[str(logged_id)].get("sender_display_name")
        == h.actors["learner"].name
    )

    for feedback_id in (anonymous_id, logged_id):
        response = h.request(
            "GET", f"/manager/feedback/{feedback_id}", state=manager
        )
        _assert_status(response, 200)
        _assert_no_private(_body(response), h.actors)
        detail = _body(response)
        assert (
            detail.get("sender_display_name")
            or detail.get("anonymous") is True
        ), detail

    # Link ngoài bị chặn và không ghi một phần.
    _assert_status(
        h.request(
            "POST", f"/manager/feedback/{logged_id}/reply",
            state=manager,
            json_body={"reply": "Xem https://evil.example/phan-hoi"},
        ),
        (400, 422),
    )
    assert h.feedback(logged_id)["admin_reply"] is None

    response = h.request(
        "POST", f"/manager/feedback/{anonymous_id}/reply",
        state=manager,
        json_body={"reply": "Đã ghi nhận góp ý ẩn danh."},
    )
    _assert_status(response, (200, 201))
    body = _body(response)
    _assert_no_private(body, h.actors)
    assert body["reply_visibility"] == "internal"
    assert body["reply_withdrawn"] is False
    assert body["admin_reply"] == "Đã ghi nhận góp ý ẩn danh."

    response = h.request(
        "POST", f"/manager/feedback/{logged_id}/reply", state=manager,
        json_body={"reply": "Đã ghi nhận góp ý của bạn."},
    )
    _assert_status(response, (200, 201))
    body = _body(response)
    _assert_no_private(body, h.actors)
    assert body["reply_visibility"] == "sender"
    assert body["reply_withdrawn"] is False

    mine = _body(h.request(
        "GET", "/feedback/mine", actor="learner", cookies={}
    ))
    mine_by_id = {str(row["id"]): row for row in mine}
    assert str(anonymous_id) not in mine_by_id
    assert mine_by_id[str(logged_id)]["admin_reply"] == (
        "Đã ghi nhận góp ý của bạn."
    )
    assert mine_by_id[str(logged_id)]["reply_visibility"] == "sender"
    assert mine_by_id[str(logged_id)]["reply_withdrawn"] is False

    other_mine = _body(h.request(
        "GET", "/feedback/mine", actor="candidate", cookies={}
    ))
    assert all(str(row["id"]) != str(logged_id) for row in other_mine)
    assert all(
        row.get("admin_reply") != "Đã ghi nhận góp ý ẩn danh."
        for row in other_mine
    )

    for status in ("in_progress", "resolved"):
        response = h.request(
            "PATCH", f"/manager/feedback/{logged_id}/status",
            state=manager,
            json_body={"status": status, "reason": "Đang xử lý kiểm thử"},
        )
        _assert_status(response, 200)
        assert h.feedback(logged_id)["status"] == status
    _assert_status(
        h.request(
            "PATCH", f"/manager/feedback/{logged_id}/status",
            state=manager,
            json_body={"status": "new", "reason": "Nhảy trạng thái sai"},
        ),
        (400, 409, 422),
    )
    assert h.feedback(logged_id)["status"] == "resolved"

    response = h.request(
        "POST", f"/manager/feedback/{logged_id}/withdraw-reply",
        state=manager, json_body={"reason": "Thu hồi để sửa nội dung"},
    )
    _assert_status(response, (200, 201))
    body = _body(response)
    assert body["reply_withdrawn"] is True
    mine = _body(h.request(
        "GET", "/feedback/mine", actor="learner", cookies={}
    ))
    mine_row = next(row for row in mine if str(row["id"]) == str(logged_id))
    assert mine_row["reply_withdrawn"] is True
    assert not mine_row.get("admin_reply")


# ---------------------------------------------------------------------------
# Role, thông báo và audit
# ---------------------------------------------------------------------------


def test_role_grant_revoke_guards_stale_version_and_old_token_immediate_403(h):
    admin = h.ensure_management("admin1")
    manager = h.ensure_management("manager1")
    candidate_id = h.actors["candidate"].id

    for path in (
        f"/manager/roles/{candidate_id}/grant-manager",
        f"/manager/roles/{h.actors['manager1'].id}/revoke-manager",
    ):
        _assert_status(
            h.request(
                "POST", path, state=manager,
                json_body={
                    "reason": "Manager tự thử đổi role",
                    "confirm": True,
                    "expected_role_version": 1,
                },
            ),
            403,
        )

    def role_action(actor_state, target_key, action, **overrides):
        payload = {
            "reason": "Lý do đổi role kiểm thử",
            "confirm": True,
            "expected_role_version": h.role_version(target_key),
        }
        payload.update(overrides)
        return h.request(
            "POST",
            f"/manager/roles/{h.actors[target_key].id}/{action}",
            state=actor_state, json_body=payload,
        )

    # Tự cấp/tự thu hồi, cấp lại Manager và hạ Admin qua đường
    # Manager đều không đổi DB.
    for target, action in (
        ("admin1", "grant-manager"),
        ("admin1", "revoke-manager"),
        ("manager1", "grant-manager"),
        ("admin2", "revoke-manager"),
    ):
        _assert_status(
            role_action(admin, target, action), (403, 409, 422)
        )
    assert h.user_row("admin1")["role"] == "admin"
    assert h.user_row("admin2")["role"] == "admin"
    assert h.user_row("manager1")["role"] == "manager"

    version = h.role_version("candidate")
    _assert_status(
        role_action(
            admin, "candidate", "grant-manager",
            expected_role_version=version + 99,
        ),
        409,
    )
    _assert_status(
        role_action(
            admin, "candidate", "grant-manager", confirm=False
        ),
        (400, 422),
    )
    _assert_status(
        role_action(admin, "candidate", "grant-manager", reason=" "),
        (400, 422),
    )
    assert h.user_row("candidate")["role"] == "user"

    # Gửi kèm role=admin không được nâng qua đường Manager: hoặc
    # schema chặn field thừa, hoặc chỉ cấp đúng manager.
    response = role_action(
        admin, "candidate", "grant-manager", role="admin"
    )
    assert response.status_code in (200, 201, 400, 422), response.text
    assert h.user_row("candidate")["role"] in ("user", "manager")
    if h.user_row("candidate")["role"] == "user":
        _assert_status(
            role_action(admin, "candidate", "grant-manager"),
            (200, 201),
        )
    assert h.user_row("candidate")["role"] == "manager"
    granted_version = h.role_version("candidate")
    assert granted_version > version

    candidate = h.enroll("candidate")
    h.step_up(candidate, remember=True, label="Candidate laptop")
    old_mgmt = candidate.cookies[MGMT_COOKIE]
    old_trusted = candidate.cookies[TRUSTED_COOKIE]
    _assert_status(
        h.request("GET", "/manager/drafts", state=candidate), 200
    )

    _assert_status(
        role_action(
            admin, "candidate", "revoke-manager",
            expected_role_version=version,
        ),
        409,
    )
    _assert_status(
        role_action(admin, "candidate", "revoke-manager"),
        (200, 201),
    )
    assert h.user_row("candidate")["role"] == "user"
    assert h.role_version("candidate") > granted_version

    # JWT cũ vẫn mang role manager và cookie cũ vẫn còn, nhưng
    # server phải đọc role DB/hủy phiên nên chặn ngay.
    _assert_status(
        h.request(
            "GET", "/manager/drafts", state=candidate,
            cookies={MGMT_COOKIE: old_mgmt},
        ),
        403,
    )
    _assert_status(
        h.request(
            "POST", "/manager/session/trusted", state=candidate,
            cookies={TRUSTED_COOKIE: old_trusted}, json_body={},
        ),
        403,
    )

    # Chỉ còn một Admin: không tự hạ/thu hồi Admin cuối cùng qua
    # đường Manager.
    h.db_exec(
        "UPDATE users SET role='user' WHERE id=:id",
        {"id": h.actors["admin2"].id},
    )
    for action in ("grant-manager", "revoke-manager"):
        _assert_status(
            role_action(admin, "admin1", action), (403, 409, 422)
        )
        assert h.user_row("admin1")["role"] == "admin"
    assert h.notifications(admin) is not None


def test_audit_and_notifications_do_not_leak_secrets(h):
    manager = h.ensure_management("manager1")
    admin = h.ensure_management("admin1")

    draft = h.create_draft(
        manager, "Nháp tạo thông báo conflict",
        [draft_item(
            "vocabulary", "update",
            vocab_update(h, "魚", "さかな", "cá theo nháp"),
            target_id=h.ids["word_conflict"],
        )],
    )
    h.draft_action(manager, draft["id"], "submit")
    _assert_status(
        h.request(
            "PATCH",
            f"/manager/direct/vocabulary/{h.ids['word_conflict']}",
            state=admin,
            json_body={
                "payload": vocab_update(h, "魚", "さかな", "cá admin sửa"),
                "reason": "Tạo conflict để kiểm thông báo",
            },
        ),
        (200, 201),
    )
    notifications = h.notifications(manager)
    assert notifications, "Manager phải nhận thông báo conflict"

    _assert_status(
        h.request(
            "POST",
            f"/manager/feedback/{h.ids['feedback_logged']}/reply",
            state=manager,
            json_body={"reply": "Trả lời để kiểm audit."},
        ),
        (200, 201),
    )

    version = h.role_version("candidate")
    _assert_status(
        h.request(
            "POST",
            f"/manager/roles/{h.actors['candidate'].id}/grant-manager",
            state=admin,
            json_body={
                "reason": "Cấp role để kiểm audit",
                "confirm": True,
                "expected_role_version": version,
            },
        ),
        (200, 201),
    )
    candidate = h.enroll("candidate")
    h.step_up(candidate, remember=True, label="Audit laptop")
    assert h.notifications(candidate), "Candidate phải có thông báo role"
    _assert_status(
        h.request(
            "POST",
            f"/manager/roles/{h.actors['candidate'].id}/revoke-manager",
            state=admin,
            json_body={
                "reason": "Thu hồi role để kiểm audit",
                "confirm": True,
                "expected_role_version": h.role_version("candidate"),
            },
        ),
        (200, 201),
    )

    admin_audit = h.db_all(
        "SELECT row_to_json(t)::text AS blob FROM admin_audit_log t"
    )
    db_audit = h.db_all(
        "SELECT row_to_json(t)::text AS blob FROM db_audit_log t"
    )
    assert admin_audit, "Thiếu admin_audit_log cho thao tác Manager"
    assert db_audit, "Thiếu db_audit_log cho thao tác Manager"
    blob = "\n".join(
        row["blob"] for row in admin_audit + db_audit
    )
    for secret in h.secrets:
        if secret:
            assert secret not in blob, "Audit lộ secret/mã/token"
    assert TEST_SECRET not in blob
    assert TEST_TOTP_KEY not in blob


def test_review_queue_marks_conflict_after_admin_kho_edit(h):
    """Regression QA tích hợp thật 15/12/2026: Admin UI sửa từ qua
    PATCH /kho/words (tab Kho cũ), không qua /manager/direct, nên
    mục pending chưa được đánh dấu conflict; hàng đợi duyệt
    /admin/review-queue phải hiện conflict trước khi Admin bấm
    duyệt (approve vẫn có hash-check chống ghi đè)."""
    manager = h.ensure_management("manager1")
    admin = h.ensure_management("admin1")
    draft = h.create_draft(
        manager, "Conflict qua Kho",
        [draft_item(
            "vocabulary", "update",
            vocab_update(h, "魚", "さかな", "cá Manager đề xuất"),
            target_id=h.ids["word_conflict"],
        )],
    )
    h.draft_action(manager, draft["id"], "submit")
    response = h.request(
        "PATCH", f"/kho/words/{h.ids['word_conflict']}", state=admin,
        json_body={"written_form": "魚", "reading": "さかな",
                   "meaning": "cá Admin sửa qua Kho"},
    )
    _assert_status(response, 200)
    queue = _body(h.request("GET", "/admin/review-queue", state=admin))
    drafts = queue.get("items") or []
    items = [it for d in drafts for it in d.get("items", [])]
    assert items and items[0]["status"] == "conflict", queue
    assert h.word(h.ids["word_conflict"])["meaning"] == "cá Admin sửa qua Kho"
