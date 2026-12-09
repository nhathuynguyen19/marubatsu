"""Test tích hợp service + Postgres thật (pgserver tạm).

Chạy alembic upgrade head lên server tạm, rồi chạy service trên
repository Postgres thật. Server + dữ liệu dọn sạch sau khi chạy
(cleanup_mode='delete'). Chạy riêng: pytest tests/test_integration_postgres.py

Lưu ý: asyncpg gắn với event loop đã tạo engine, nên mỗi test chạy
TOÀN BỘ (tạo engine + seed + service + assert + dọn) trong một
asyncio.run duy nhất — không dùng helper run() từng bước.
"""

import asyncio
import os
import tempfile
import uuid
from datetime import datetime, timezone

import pytest

from app.models import Base
from tests.world import USER1, utc


@pytest.fixture(scope="module")
def pg_uri():
    import pgserver

    tmp = tempfile.mkdtemp(prefix="marubatsu-it-")
    server = pgserver.get_server(tmp, cleanup_mode="delete")
    uri = server.get_uri()
    async_uri = uri.replace("postgresql://", "postgresql+asyncpg://", 1)
    # Đặt trước khi app.config được import lần đầu (alembic đọc URL này).
    os.environ["DATABASE_URL"] = async_uri
    from alembic import command
    from alembic.config import Config

    command.upgrade(Config("alembic.ini"), "head")
    yield async_uri
    server.cleanup()


def _services(session):
    from app.repositories.postgres import (
        PostgresCourseRepository,
        PostgresCustomWordRepository,
        PostgresGrammarPointRepository,
        PostgresLearningProgressRepository,
        PostgresLessonRepository,
        PostgresRefreshTokenRepository,
        PostgresUserRepository,
        PostgresUserStudyStateRepository,
        PostgresWordCharacterRepository,
        PostgresWordKanjiRepository,
        PostgresWordOccurrenceRepository,
        PostgresWordRepository,
        PostgresWrittenCharacterRepository,
    )
    from app.services.auth import DefaultAuthService, DevMailer
    from app.services.catalog import DefaultCatalogService
    from app.services.grading import DefaultGradingService
    from app.services.study_state import DefaultStudyStateService
    from app.services.sync import DefaultSyncService
    from app.services.words import DefaultWordService

    repos = dict(
        users=PostgresUserRepository(session),
        courses=PostgresCourseRepository(session),
        lessons=PostgresLessonRepository(session),
        words=PostgresWordRepository(session),
        occurrences=PostgresWordOccurrenceRepository(session),
        grammar_points=PostgresGrammarPointRepository(session),
        characters=PostgresWrittenCharacterRepository(session),
        word_characters=PostgresWordCharacterRepository(session),
        word_kanji=PostgresWordKanjiRepository(session),
        custom_words=PostgresCustomWordRepository(session),
        progress=PostgresLearningProgressRepository(session),
        study_states=PostgresUserStudyStateRepository(session),
        refresh_tokens=PostgresRefreshTokenRepository(session),
    )
    mailer = DevMailer()
    return repos, {
        "grading": DefaultGradingService(
            session,
            progress=repos["progress"],
            words=repos["words"],
            custom_words=repos["custom_words"],
        ),
        "words": DefaultWordService(
            session,
            words=repos["words"],
            occurrences=repos["occurrences"],
            lessons=repos["lessons"],
            courses=repos["courses"],
            custom_words=repos["custom_words"],
            progress=repos["progress"],
            study_states=repos["study_states"],
            word_characters=repos["word_characters"],
            word_kanji=repos["word_kanji"],
        ),
        "sync": DefaultSyncService(
            courses=repos["courses"],
            lessons=repos["lessons"],
            words=repos["words"],
            occurrences=repos["occurrences"],
            grammar_points=repos["grammar_points"],
            custom_words=repos["custom_words"],
            progress=repos["progress"],
            study_states=repos["study_states"],
        ),
        "study_state": DefaultStudyStateService(
            session, study_states=repos["study_states"]
        ),
        "catalog": DefaultCatalogService(
            courses=repos["courses"],
            lessons=repos["lessons"],
            words=repos["words"],
            occurrences=repos["occurrences"],
            grammar_points=repos["grammar_points"],
            characters=repos["characters"],
            word_characters=repos["word_characters"],
        ),
        "auth": DefaultAuthService(
            session,
            users=repos["users"],
            refresh_tokens=repos["refresh_tokens"],
            mailer=mailer,
            secret_key="integration-test-secret-key-1234",
        ),
        "mailer": mailer,
    }


async def _seed(session, repos):
    """Khóa A1-1 (L1 Katsudoo, L2 Rikai) + từ あかるい + user."""
    from app.models import Course, Lesson, User, Word, WordOccurrence

    user = User(
        id=USER1,
        email="test@marubatsu.local",
        password_hash="x" * 60,
        name="Test",
    )
    await repos["users"].add(user)
    course = Course(id=uuid.uuid4(), code="A1-1", name="Khóa A1-1")
    await repos["courses"].add(course)
    l1 = Lesson(
        id=uuid.uuid4(),
        course_id=course.id,
        name="L1 Katsudoo",
        lesson_number=1,
        book_type="Katsudoo",
    )
    l2 = Lesson(
        id=uuid.uuid4(),
        course_id=course.id,
        name="L2 Rikai",
        lesson_number=2,
        book_type="Rikai",
    )
    await repos["lessons"].add(l1)
    await repos["lessons"].add(l2)
    word = Word(
        id=uuid.uuid4(),
        lesson_id=l1.id,
        written_form="あかるい",
        reading="あかるい",
        meaning="sáng, tươi sáng",
        created_at=utc(2026, 12, 1),
    )
    await repos["words"].add(word)
    await repos["occurrences"].add(
        WordOccurrence(lesson_id=l1.id, word_id=word.id)
    )
    await repos["occurrences"].add(
        WordOccurrence(lesson_id=l2.id, word_id=word.id)
    )
    await session.commit()
    return {"user": user, "course": course, "l1": l1, "l2": l2, "word": word}


async def _truncate(session):
    from sqlalchemy import text

    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    await session.execute(text(f"TRUNCATE {tables} CASCADE"))
    await session.commit()


async def _run_test(pg_uri, body):
    """Một test = một loop: tạo engine + session, chạy body, dọn, đóng."""
    from sqlalchemy.ext.asyncio import (
        AsyncSession,
        async_sessionmaker,
        create_async_engine,
    )

    engine = create_async_engine(pg_uri)
    maker = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    session = maker()
    try:
        await body(session)
    finally:
        await _truncate(session)
        await session.close()
        await engine.dispose()


def test_grade_persists_and_transitions(pg_uri):
    async def body(session):
        repos, svc = _services(session)
        seed = await _seed(session, repos)
        word = seed["word"]
        row = await svc["grading"].grade_word(
            user_id=USER1,
            word_id=word.id,
            grade="good",
            difficulty=5.28,
            stability=3.17,
            now=utc(2026, 12, 9),
        )
        assert row.mastery_level == "known" and row.reps == 1
        again = await repos["progress"].get_by_user_word(USER1, word.id)
        assert again.id == row.id
        assert float(again.stability) == 3.17
        row2 = await svc["grading"].grade_word(
            user_id=USER1,
            word_id=word.id,
            grade="again",
            difficulty=4.66,
            stability=2.44,
        )
        assert row2.mastery_level == "forgotten" and row2.reps == 0
        from app.services.errors import GradingRejectedError

        with pytest.raises(GradingRejectedError):
            await svc["grading"].grade_word(
                user_id=USER1,
                word_id=word.id,
                grade="hard",
                difficulty=6.0,
                stability=2.0,
            )

    asyncio.run(_run_test(pg_uri, body))


def test_custom_word_link_flow_real_db(pg_uri):
    async def body(session):
        from app.models import Word

        repos, svc = _services(session)
        seed = await _seed(session, repos)
        result = await svc["words"].create_custom_word(
            user_id=USER1,
            lesson_id=seed["l2"].id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn bè",
        )
        assert result.kind == "created"
        takai = Word(
            id=uuid.uuid4(),
            lesson_id=seed["l1"].id,
            written_form="高い",
            reading="たかい",
            meaning="cao",
            created_at=utc(2026, 12, 1),
        )
        await repos["words"].add(takai)
        await session.commit()
        linked = await svc["words"].create_custom_word(
            user_id=USER1,
            lesson_id=seed["l2"].id,
            written_form="高い",
            reading="たかい",
            meaning="đắt",
        )
        assert linked.kind == "linked"
        occ = await repos["occurrences"].get_by_lesson_and_word(
            seed["l2"].id, takai.id
        )
        assert occ is not None
        customs = await repos["custom_words"].list_by_user(USER1)
        assert [c.written_form for c in customs] == ["ともだち"]

    asyncio.run(_run_test(pg_uri, body))


def test_election_real_db(pg_uri):
    async def body(session):
        repos, svc = _services(session)
        seed = await _seed(session, repos)
        word = seed["word"]
        result = await svc["words"].remove_origin_occurrence(
            word_id=word.id, is_admin=True
        )
        assert result.kind == "elected"
        assert result.new_lesson_id == seed["l2"].id
        fresh = await repos["words"].get_by_id(word.id)
        assert fresh.lesson_id == seed["l2"].id
        assert fresh.id == word.id

    asyncio.run(_run_test(pg_uri, body))


def test_soft_delete_restore_real_db(pg_uri):
    async def body(session):
        repos, svc = _services(session)
        seed = await _seed(session, repos)
        word = seed["word"]
        await svc["words"].soft_delete_word(word_id=word.id, is_admin=True)
        assert await repos["words"].get_by_id(word.id) is None
        deleted = await repos["words"].get_by_id(
            word.id, include_deleted=True
        )
        assert deleted.is_deleted is True
        await svc["words"].restore_word(word_id=word.id, is_admin=True)
        assert await repos["words"].get_by_id(word.id) is not None

    asyncio.run(_run_test(pg_uri, body))


def test_hard_delete_kho_word_clears_current_word_real_db(pg_uri):
    # Phương án (b) — điểm lưu ý 2/4, trên Postgres thật: từ đang là
    # current_word_id thì gỡ về NULL rồi mới xóa, không lỗi FK.
    async def body(session):
        from app.models import UserStudyState

        repos, svc = _services(session)
        seed = await _seed(session, repos)
        word = seed["word"]
        checkpoint = {"due": ["x"], "step": 2}
        await repos["study_states"].upsert(
            UserStudyState(
                user_id=USER1,
                scope_key="lesson:1",
                current_word_id=word.id,
                checkpoint=dict(checkpoint),
            )
        )
        await svc["words"].delete_word_from_kho(
            word_id=word.id, is_admin=True
        )
        assert await repos["words"].get_by_id(
            word.id, include_deleted=True
        ) is None
        state = await repos["study_states"].get_by_user_scope(
            USER1, "lesson:1"
        )
        assert state is not None
        assert state.current_word_id is None
        assert state.checkpoint == checkpoint

    asyncio.run(_run_test(pg_uri, body))


def test_sync_delta_real_db(pg_uri):
    async def body(session):
        from app.models import Word

        repos, svc = _services(session)
        seed = await _seed(session, repos)
        new_word = Word(
            id=uuid.uuid4(),
            lesson_id=seed["l1"].id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn bè",
            created_at=utc(2026, 12, 5),
        )
        await repos["words"].add(new_word)
        await session.commit()
        delta = await svc["sync"].get_delta(
            user_id=USER1, since=utc(2026, 12, 3)
        )
        assert {w.id for w in delta.words} == {new_word.id}
        assert len(delta.courses) == 1
        assert len(delta.lessons) == 2

    asyncio.run(_run_test(pg_uri, body))


def test_auth_register_verify_login_refresh_real_db(pg_uri):
    """Auth end-to-end trên Postgres thật: đăng ký → xác minh → đăng
    nhập → xoay refresh → đăng xuất (Đ6/Đ7/Đ8/Đ9)."""

    async def body(session):
        from app.services.errors import AuthenticationError, ForbiddenError

        repos, svc = _services(session)
        auth = svc["auth"]
        result = await auth.register(
            email="tich-hop@marubatsu.local",
            password="matkhau123",
            name="Tích hợp",
        )
        assert result.user_id is not None and not result.already_exists
        # Đ6: chưa xác minh thì không đăng nhập được.
        with pytest.raises(ForbiddenError):
            await auth.login(
                email="tich-hop@marubatsu.local", password="matkhau123"
            )
        token = svc["mailer"].sent[-1].token
        user = await auth.verify_email(token=token)
        assert user.email_verified_at is not None
        login = await auth.login(
            email="tich-hop@marubatsu.local",
            password="matkhau123",
            device_label="pytest",
        )
        assert login.roles == ["user"] and login.access_token
        claims = auth.decode_access_token(token=login.access_token)
        assert claims.user_id == user.id
        # Xoay refresh: token cũ chết, token mới sống.
        rotated = await auth.refresh(refresh_token=login.refresh_token)
        assert rotated.refresh_token != login.refresh_token
        with pytest.raises(AuthenticationError):
            await auth.refresh(refresh_token=login.refresh_token)
        # Đăng xuất: refresh còn lại cũng chết.
        await auth.logout(refresh_token=rotated.refresh_token)
        with pytest.raises(AuthenticationError):
            await auth.refresh(refresh_token=rotated.refresh_token)

    asyncio.run(_run_test(pg_uri, body))


def test_auth_password_reset_real_db(pg_uri):
    """Quên mật khẩu trên Postgres thật: link reset 1 lần, đặt lại
    xong thu hồi refresh token cũ (§7.5/§7.7)."""

    async def body(session):
        from app.services.errors import AuthenticationError

        repos, svc = _services(session)
        auth = svc["auth"]
        await auth.register(
            email="quen@marubatsu.local",
            password="matkhau123",
            name="Quên",
        )
        token = svc["mailer"].sent[-1].token
        await auth.verify_email(token=token)
        login = await auth.login(
            email="quen@marubatsu.local", password="matkhau123"
        )
        await auth.request_password_reset(email="quen@marubatsu.local")
        reset_token = svc["mailer"].sent[-1].token
        await auth.reset_password(
            token=reset_token, new_password="matkhau-moi-1"
        )
        # Refresh token cũ bị thu hồi.
        with pytest.raises(AuthenticationError):
            await auth.refresh(refresh_token=login.refresh_token)
        # Đăng nhập bằng mật khẩu mới được, cũ không được.
        ok = await auth.login(
            email="quen@marubatsu.local", password="matkhau-moi-1"
        )
        assert ok.access_token
        with pytest.raises(AuthenticationError):
            await auth.login(
                email="quen@marubatsu.local", password="matkhau123"
            )
        # Link reset chỉ dùng 1 lần.
        with pytest.raises(AuthenticationError):
            await auth.reset_password(
                token=reset_token, new_password="matkhau-moi-2"
            )

    asyncio.run(_run_test(pg_uri, body))
