"""Regression prune audit theo nhóm 90/365/730 ngày (14/12/2026).

Exact-sequence trên Postgres thật (pgserver tạm, alembic head):
seed dòng audit quá hạn/trong hạn từng nhóm + admin_audit_log +
bảng chưa phân loại + dữ liệu nghiệp vụ -> dry-run chỉ đếm ->
apply xóa đúng dòng quá hạn (legal hold giữ bảng được loại trừ)
-> apply lần hai 0 dòng -> dữ liệu nghiệp vụ nguyên vẹn ->
guard append-only vẫn chặn DELETE trực tiếp.

Chạy riêng: pytest tests/test_audit_retention_prune.py
"""

import asyncio
import importlib.util
import os
import tempfile
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.audit_retention import (
    ADMIN_AUDIT_RETENTION_DAYS,
    ALL_AUDITED_TABLES,
    AUDIT_RETENTION_GROUPS,
    prune_audit,
    retention_days_for,
)
from app.models import Base


def _load_migration(name):
    path = Path("alembic/versions") / name
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_groups_cover_every_audited_table_exactly_once():
    # Mọi bảng nghiệp vụ (trừ admin_audit_log riêng 730 ngày và
    # db_audit_log là chính bảng nhật ký, không tự audit/prune theo table_name)
    # phải được phân loại đúng một nhóm; bảng mới gắn trigger mà
    # chưa phân loại sẽ làm test này đỏ thay vì bị prune ngầm
    # hoặc giữ vô hạn không ai biết.
    # db_audit_log la bang nhat ky (khong tu audit), admin rieng.
    assert ALL_AUDITED_TABLES == set(Base.metadata.tables) - {
        "admin_audit_log", "db_audit_log"}
    seen = [t for _d, ts in AUDIT_RETENTION_GROUPS.values()
            for t in ts]
    assert len(seen) == len(set(seen)) == 38  # +2 bảng chuông V42
    assert retention_days_for("learning_progress") == 90
    assert retention_days_for("refresh_tokens") == 90
    assert retention_days_for("users") == 365
    assert retention_days_for("feedbacks") == 365
    assert retention_days_for("words") == 730
    assert retention_days_for("admin_audit_log") == 730
    assert retention_days_for("bang_chua_phan_loai") is None


def test_migration_groups_match_python_groups():
    # V42 thay hàm prune grouped để phân loại 2 bảng chuông;
    # V41 là bản lịch sử trước khi bảng chuông tồn tại.
    mod = _load_migration("d42e3f4a5b6c_v42_announcements.py")
    assert mod.down_revision == "c41d2e3f4a5b"
    assert mod.GROUPS == AUDIT_RETENTION_GROUPS
    assert mod.ADMIN_AUDIT_RETENTION_DAYS == ADMIN_AUDIT_RETENTION_DAYS


def test_v37_merge_revision_keeps_single_head_for_main_release():
    # Main/production đã có V36 chỉ nối ranking_public; release
    # audit prune phải đi cùng V35 audit + merge revision V37.
    # Thiếu V37 thì main có hai head (V35 audit và V36). Trên dev
    # V35 audit đã là tổ tiên của V36, V37 vẫn là mergepoint rỗng
    # và toàn đồ thị chỉ còn một head.
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(Config("alembic.ini"))
    assert len(script.get_heads()) == 1

    v37 = _load_migration(
        "e37a8b9c0d1e_v37_merge_audit_prune_branch.py")
    assert v37.revision == "e37a8b9c0d1e"
    assert tuple(v37.down_revision) == (
        "d36e7f8a9b0c", "c35d5e6f7a8b")

    revisions = {
        rev.revision: rev for rev in script.walk_revisions()}
    assert revisions["c35d5e6f7a8b"].down_revision == "b34c5d6e7f8a"
    assert revisions["c35d6e7f8a9b"].down_revision == "b34c5d6e7f8a"
    # Dev: V36 noi ca hai V35; main: V36 chi noi ranking_public
    # (chuoi don) va V37 moi gop nhanh audit.
    v36_down = revisions["d36e7f8a9b0c"].down_revision
    v36_down = {v36_down} if isinstance(v36_down, str) else set(v36_down)
    assert v36_down in ({"c35d6e7f8a9b"},
                        {"c35d5e6f7a8b", "c35d6e7f8a9b"})


@pytest.fixture(scope="module")
def pg_uri():
    pgserver = pytest.importorskip("pgserver")

    tmp = tempfile.mkdtemp(prefix="marubatsu-audit-prune-")
    server = pgserver.get_server(tmp, cleanup_mode="delete")
    uri = server.get_uri()
    async_uri = uri.replace("postgresql://", "postgresql+asyncpg://", 1)
    os.environ["DATABASE_URL"] = async_uri
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config("alembic.ini"), "head")
    yield async_uri
    server.cleanup()


# (table_name, age_days, còn sau apply?) — mốc biên ±1 ngày/giờ.
SEED = [
    ("learning_progress", 91, False),
    ("learning_progress", 89, True),
    ("refresh_tokens", 200, False),
    ("ranking_events", 91, False),
    ("abuse_alerts", 91, False),
    ("users", 366, False),
    ("users", 364, True),
    ("feedbacks", 400, True),   # legal hold qua exclude_tables
    ("custom_words", 366, False),
    ("words", 731, False),
    ("words", 729, True),
    ("courses", 800, False),
    ("bang_chua_phan_loai", 2000, True),  # chưa phân loại: giữ
]


def test_prune_exact_sequence(pg_uri):
    asyncio.run(_run(pg_uri))


async def _run(pg_uri):
    engine = create_async_engine(pg_uri)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as s:
        # Dữ liệu nghiệp vụ thật: prune không được đụng.
        course_id = uuid.uuid4()
        await s.execute(text(
            "INSERT INTO courses (id, code, name) "
            "VALUES (:id, 'PRUNE-TEST', 'Prune test')"),
            {"id": course_id})
        for table, age, _keep in SEED:
            await s.execute(text(
                "INSERT INTO db_audit_log "
                "(action, change_kind, table_name, row_pk, source, "
                " created_at) VALUES ('UPDATE', 'update', :t, :pk, "
                " 'test:prune', now() - make_interval(days => :age))"),
                {"t": table, "pk": f"{table}-{age}", "age": age})
        for age in (731, 729):
            await s.execute(text(
                "INSERT INTO admin_audit_log "
                "(action, target_type, created_at) VALUES "
                "('test.prune', 'test', "
                " now() - make_interval(days => :age))"),
                {"age": age})
        await s.commit()

        async def audit_pks():
            rows = (await s.execute(text(
                "SELECT row_pk FROM db_audit_log "
                "WHERE source = 'test:prune' ORDER BY row_pk"
            ))).scalars().all()
            return set(rows)

        before = await audit_pks()
        assert len(before) == len(SEED)

        # 1) Dry-run: đếm đúng, không xóa dòng nào.
        dry = {r["group_name"]: r["affected"] for r in
               await prune_audit(
                   s, dry_run=True, exclude_tables=("feedbacks",),
                   batch_size=2)}
        await s.rollback()
        assert dry == {
            "progress_refresh_90d": 4,
            "account_feedback_365d": 2,   # feedbacks đang hold
            "content_730d": 2,
            "admin_audit_730d": 1,
            "unclassified_kept": 1,
        }
        assert await audit_pks() == before

        # 2) Apply (batch nhỏ để chạy nhiều lô): xóa đúng quá hạn.
        applied = {r["group_name"]: r["affected"] for r in
                   await prune_audit(
                       s, dry_run=False,
                       exclude_tables=("feedbacks",), batch_size=2)}
        await s.commit()
        assert applied == dry
        expected_kept = {f"{t}-{age}" for t, age, keep in SEED if keep}
        assert await audit_pks() == expected_kept
        admin_left = await s.scalar(text(
            "SELECT count(*) FROM admin_audit_log "
            "WHERE action = 'test.prune'"))
        assert admin_left == 1

        # 3) Idempotent: apply lần hai xóa 0 (hold/unclassified
        #    vẫn báo giữ nguyên).
        again = {r["group_name"]: r["affected"] for r in
                 await prune_audit(
                     s, dry_run=False,
                     exclude_tables=("feedbacks",), batch_size=2)}
        await s.commit()
        assert again == {
            "progress_refresh_90d": 0,
            "account_feedback_365d": 0,
            "content_730d": 0,
            "admin_audit_730d": 0,
            "unclassified_kept": 1,
        }
        assert await audit_pks() == expected_kept

        # 4) Dữ liệu nghiệp vụ nguyên vẹn + guard append-only còn.
        assert await s.scalar(text(
            "SELECT count(*) FROM courses WHERE id = :id"),
            {"id": course_id}) == 1
        with pytest.raises(Exception):
            await s.execute(text(
                "DELETE FROM db_audit_log "
                "WHERE source = 'test:prune'"))
        await s.rollback()
    await engine.dispose()
