"""Regression V32 — audit mọi ghi DB bằng trigger Postgres.

Exact-sequence trên Postgres thật (pgserver tạm, alembic head):
tạo/sửa/xóa mềm/khôi phục/xóa cứng từ qua context API có actor;
SQL trực tiếp không context vẫn có log source=database/unknown;
script đặt source riêng; rollback không để audit mồ côi; secret
che (password_hash/token_hash/email); audit append-only (guard
chặn UPDATE/DELETE, ngoại lệ FK actor SET NULL); counts không
tính is_deleted; trigger V32 phủ 24 bảng gốc; ranking/abuse thêm trigger ở V33/V34, chỉ admin_audit_log + db_audit_log trừ.

Chạy riêng: pytest tests/test_db_audit_v32.py
"""

import asyncio
import os
import tempfile
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.audit_context import (
    clear_context,
    install_audit_context_listener,
    set_actor,
    set_audit_context,
    set_request_context,
)
from app.models import Base


@pytest.fixture(scope="module")
def pg_uri():
    pgserver = pytest.importorskip("pgserver")

    tmp = tempfile.mkdtemp(prefix="marubatsu-audit-")
    server = pgserver.get_server(tmp, cleanup_mode="delete")
    uri = server.get_uri()
    async_uri = uri.replace("postgresql://", "postgresql+asyncpg://", 1)
    os.environ["DATABASE_URL"] = async_uri
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config("alembic.ini"), "head")
    yield async_uri
    server.cleanup()


def test_trigger_coverage_static():
    """24 bảng V32 có trigger; ranking/abuse ở V33/V34, admin/db audit trừ."""
    import importlib.util
    from pathlib import Path

    path = Path("alembic/versions/f32a4b5c6d7e_v32_db_audit_log_trigger.py")
    spec = importlib.util.spec_from_file_location("v32", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.down_revision == "e31a2b3c4d5e"
    tables = set(Base.metadata.tables)
    assert len(tables) == 31  # 24 V32 + admin/db audit + abuse + 2 ranking + chatbot prompt V38 + grade_history V40
    assert set(mod.AUDIT_TABLES) == tables - {
        "admin_audit_log", "db_audit_log", "abuse_alerts",
        "ranking_events", "ranking_league_members",
        "chatbot_prompt_versions", "grade_history"}
    for table, pk_cols in mod.AUDIT_TABLES.items():
        real_pk = [c.name for c in
                   Base.metadata.tables[table].primary_key.columns]
        assert list(pk_cols) == real_pk, table


async def _audit_rows(session, table, pk):
    return (await session.execute(text(
        "SELECT action, change_kind, actor_id::text, actor_role, "
        "source, request_id, db_user, before, after, diff, "
        "changed_columns FROM db_audit_log "
        "WHERE table_name=:t AND row_pk=:p ORDER BY seq"
    ), {"t": table, "p": str(pk)})).mappings().all()


def test_db_audit_exact_sequence(pg_uri):
    async def scenario():
        engine = create_async_engine(pg_uri)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        install_audit_context_listener(factory)
        admin_id = uuid.uuid4()
        course_id, lesson_id, word_id = (uuid.uuid4() for _ in range(3))

        # 1) Ghi qua "API": context request + actor admin.
        set_request_context(request_id="req-test-1", ip="127.0.0.1",
                            user_agent="pytest")
        set_actor(admin_id, ["admin"])
        async with factory() as s:
            await s.execute(text(
                "INSERT INTO users (id, email, username, password_hash,"
                " role) VALUES (:i,'admin@example.com','admin1',"
                " :h,'admin')"), {"i": admin_id, "h": "x" * 60})
            await s.execute(text(
                "INSERT INTO courses (id, code, name) "
                "VALUES (:i,'A1','A1')"), {"i": course_id})
            await s.execute(text(
                "INSERT INTO lessons (id, course_id, name,"
                " lesson_number, book_type) VALUES "
                "(:i,:c,'L1',1,'Katsudoo')"),
                {"i": lesson_id, "c": course_id})
            await s.execute(text(
                "INSERT INTO words (id, lesson_id, written_form,"
                " reading, meaning) VALUES (:i,:l,'撮影','さつえい',"
                " 'chụp ảnh')"), {"i": word_id, "l": lesson_id})
            await s.commit()
        clear_context()

        async with factory() as s:
            rows = await _audit_rows(s, "words", word_id)
            assert len(rows) == 1
            r = rows[0]
            assert (r["action"], r["change_kind"]) == ("INSERT", "insert")
            assert r["actor_id"] == str(admin_id)
            assert r["actor_role"] == "admin"
            assert r["source"] == "api"
            assert r["request_id"] == "req-test-1"
            assert r["after"]["written_form"] == "撮影"
            # Secret che: password_hash + email một phần.
            urows = await _audit_rows(s, "users", admin_id)
            assert urows[0]["after"]["password_hash"] == "[redacted]"
            assert urows[0]["after"]["email"] == "a***@example.com"

        # 2) Sửa -> xóa mềm -> khôi phục -> xóa mềm (context API).
        set_request_context(request_id="req-test-2", ip=None,
                            user_agent=None)
        set_actor(admin_id, ["admin"])
        async with factory() as s:
            await s.execute(text(
                "UPDATE words SET meaning='quay phim' WHERE id=:i"),
                {"i": word_id})
            await s.execute(text(
                "UPDATE words SET is_deleted=true WHERE id=:i"),
                {"i": word_id})
            await s.commit()
        async with factory() as s:
            # counts không tính is_deleted
            n = await s.scalar(text(
                "SELECT count(*) FROM words WHERE NOT is_deleted"))
            assert n == 0
            await s.execute(text(
                "UPDATE words SET is_deleted=false WHERE id=:i"),
                {"i": word_id})
            await s.commit()
        clear_context()
        async with factory() as s:
            rows = await _audit_rows(s, "words", word_id)
            kinds = [r["change_kind"] for r in rows]
            assert kinds == ["insert", "update", "soft_delete",
                             "restore"], kinds
            assert rows[1]["diff"]["meaning"]["old"] == "chụp ảnh"
            assert rows[1]["diff"]["meaning"]["new"] == "quay phim"
            assert "meaning" in rows[1]["changed_columns"]

        # 3) SQL trực tiếp không context: vẫn log, unknown.
        async with factory() as s:
            await s.execute(text(
                "UPDATE words SET is_deleted=true WHERE id=:i"),
                {"i": word_id})
            await s.commit()
            rows = await _audit_rows(s, "words", word_id)
            last = rows[-1]
            assert last["change_kind"] == "soft_delete"
            assert last["source"] == "database/unknown"
            assert last["actor_id"] is None
            assert last["db_user"]  # Postgres tự ghi

        # 4) Script đặt source riêng + xóa cứng.
        async with factory() as s:
            await set_audit_context(
                s, source="script:test_import", reason="regression")
            await s.execute(text("DELETE FROM words WHERE id=:i"),
                            {"i": word_id})
            await s.commit()
            rows = await _audit_rows(s, "words", word_id)
            last = rows[-1]
            assert (last["action"], last["change_kind"]) == (
                "DELETE", "delete")
            assert last["source"] == "script:test_import"
            assert last["before"]["written_form"] == "撮影"

        # 5) Rollback: không audit mồ côi, không dữ liệu.
        ghost_id = uuid.uuid4()
        async with factory() as s:
            await s.execute(text(
                "INSERT INTO courses (id, code, name) "
                "VALUES (:i,'XX','ghost')"), {"i": ghost_id})
            await s.rollback()
        async with factory() as s:
            assert await _audit_rows(s, "courses", ghost_id) == []
            assert await s.scalar(text(
                "SELECT count(*) FROM courses WHERE id=:i"),
                {"i": ghost_id}) == 0

        # 6) Append-only: UPDATE/DELETE audit bị guard chặn;
        #    prune sàn 30 ngày; maintenance mới xóa được.
        async with factory() as s:
            with pytest.raises(Exception):
                await s.execute(text(
                    "UPDATE db_audit_log SET source='x'"))
                await s.commit()
            await s.rollback()
            with pytest.raises(Exception):
                await s.execute(text("DELETE FROM db_audit_log"))
                await s.commit()
            await s.rollback()
            with pytest.raises(Exception):
                await s.scalar(text("SELECT db_audit_prune(7)"))
            await s.rollback()
            # Retention hợp lệ (0 dòng cũ hơn 3650 ngày) chạy được.
            assert await s.scalar(
                text("SELECT db_audit_prune(3650)")) == 0
            await s.commit()

        # 7) admin_audit_log: guard chặn sửa, nhưng FK actor
        #    SET NULL khi xóa user vẫn chạy.
        async with factory() as s:
            await s.execute(text(
                "INSERT INTO admin_audit_log (actor_id, action,"
                " target_type) VALUES (:a,'test.act','word')"),
                {"a": admin_id})
            await s.commit()
            with pytest.raises(Exception):
                await s.execute(text(
                    "UPDATE admin_audit_log SET action='x'"))
                await s.commit()
            await s.rollback()
            await s.execute(text("DELETE FROM users WHERE id=:i"),
                            {"i": admin_id})
            await s.commit()
            actor = await s.scalar(text(
                "SELECT actor_id FROM admin_audit_log "
                "WHERE action='test.act'"))
            assert actor is None
            # Xóa user cũng được trigger ghi (actor không FK).
            urows = await _audit_rows(s, "users", admin_id)
            assert urows[-1]["action"] == "DELETE"
            assert urows[-1]["before"]["password_hash"] == "[redacted]"

        await engine.dispose()

    asyncio.run(scenario())
