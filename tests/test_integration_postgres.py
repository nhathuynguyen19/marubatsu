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
        PostgresGrammarFoundationRepository,
        PostgresGrammarPointRepository,
        PostgresKanjiRepository,
        PostgresLearningProgressRepository,
        PostgresLessonRepository,
        PostgresRefreshTokenRepository,
        PostgresUserConsentRepository,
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
        kanji=PostgresKanjiRepository(session),
        foundations=PostgresGrammarFoundationRepository(session),
        characters=PostgresWrittenCharacterRepository(session),
        word_characters=PostgresWordCharacterRepository(session),
        word_kanji=PostgresWordKanjiRepository(session),
        custom_words=PostgresCustomWordRepository(session),
        progress=PostgresLearningProgressRepository(session),
        study_states=PostgresUserStudyStateRepository(session),
        refresh_tokens=PostgresRefreshTokenRepository(session),
        consents=PostgresUserConsentRepository(session),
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
            session,
            courses=repos["courses"],
            lessons=repos["lessons"],
            words=repos["words"],
            occurrences=repos["occurrences"],
            grammar_points=repos["grammar_points"],
            kanji=repos["kanji"],
            foundations=repos["foundations"],
            characters=repos["characters"],
            custom_words=repos["custom_words"],
            progress=repos["progress"],
            study_states=repos["study_states"],
        ),
        "study_state": DefaultStudyStateService(
            session, study_states=repos["study_states"]
        ),
        "catalog": DefaultCatalogService(
            session,
            courses=repos["courses"],
            lessons=repos["lessons"],
            words=repos["words"],
            occurrences=repos["occurrences"],
            grammar_points=repos["grammar_points"],
            kanji=repos["kanji"],
            foundations=repos["foundations"],
            characters=repos["characters"],
            word_characters=repos["word_characters"],
        ),
        "auth": DefaultAuthService(
            session,
            users=repos["users"],
            custom_words=repos["custom_words"],
            progress=repos["progress"],
            study_states=repos["study_states"],
            refresh_tokens=repos["refresh_tokens"],
            consents=repos["consents"],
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
        username="test_user",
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
        assert linked.occurrence is None  # (A): user không chèn occurrence
        occ = await repos["occurrences"].get_by_lesson_and_word(
            seed["l2"].id, takai.id
        )
        assert occ is None
        customs = await repos["custom_words"].list_by_user(USER1)
        # (A): link giữ lại custom row nên còn cả 2 dòng; so sánh
        # theo tập vì list_by_user xếp theo PK (UUID), không theo
        # thứ tự tạo.
        assert {c.written_form for c in customs} == {"ともだち", "高い"}
        assert linked.custom_word is not None
        assert linked.custom_word.word_id == takai.id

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


def test_list_by_ids_real_db(pg_uri):
    # Batch 1 query thay N+1 get_by_id trong list_words_in_lesson —
    # chay SQL that tren Postgres (IN + bo loc visibility nhu cu).
    async def body(session):
        from app.models import Word

        repos, svc = _services(session)
        seed = await _seed(session, repos)
        word = seed["word"]
        word2 = Word(
            id=uuid.uuid4(),
            lesson_id=seed["l1"].id,
            written_form="高い",
            reading="たかい",
            meaning="cao",
            created_at=utc(2026, 12, 1),
        )
        await repos["words"].add(word2)
        await session.commit()
        rows = await repos["words"].list_by_ids([word2.id, word.id])
        assert {r.id for r in rows} == {word.id, word2.id}
        assert await repos["words"].list_by_ids([]) == []
        assert await repos["words"].list_by_ids([uuid.uuid4()]) == []
        # Tu da xoa mem thi batch khong tra (giong get_by_id).
        await svc["words"].soft_delete_word(word_id=word.id, is_admin=True)
        rows = await repos["words"].list_by_ids([word.id, word2.id])
        assert {r.id for r in rows} == {word2.id}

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


def test_bosung_duplicate_real_db(pg_uri):
    """Kiểm tra trùng khi thêm từ ở Bổ sung, trên Postgres thật:
    trùng Kho cùng bài → thành link (dùng occurrence đã có, không
    tạo occurrence thứ 2) — (a1); trùng từ tự tạo ở bài KHÁC → hộp
    chọn + thay nghĩa mới; trùng từ tự tạo cùng bài → chặn phẳng
    (Đ16 điểm 1, kiểm ở tests/test_words.py); từ Kho đã xóa mềm thì
    không tính là trùng (Đ18 d1); trùng Kho bài khác → thành link,
    gộp tiến độ theo Đ4-a, nghĩa tự tạo bỏ (Đ17)."""

    async def body(session):
        from app.models import Word

        repos, svc = _services(session)
        seed = await _seed(session, repos)
        words = svc["words"]

        # 1. Trùng Kho cùng bài (あかるい đã có ở L1) → thành link
        # (a1 luật làm lại); dùng occurrence đã có, không tạo thêm.
        linked = await words.create_custom_word(
            user_id=USER1,
            lesson_id=seed["l1"].id,
            written_form="あかるい",
            reading="あかるい",
            meaning="sáng",
        )
        assert linked.kind == "linked"
        assert linked.word.id == seed["word"].id
        assert linked.occurrence is not None
        occs_l1 = await repos["occurrences"].list_by_lesson(seed["l1"].id)
        assert len(
            [o for o in occs_l1 if o.word_id == seed["word"].id]
        ) == 1  # không tạo occurrence thứ 2
        assert await repos["custom_words"].list_by_user(USER1) == []

        # 2. Trùng từ tự tạo ở bài KHÁC → hộp chọn, rồi chọn thay nghĩa mới.
        # (Đ16 điểm 1: trùng cùng bài chặn phẳng, nên ca hộp chọn phải
        # khác bài — từ gốc ở l2, lần trùng ở l1.)
        first = await words.create_custom_word(
            user_id=USER1,
            lesson_id=seed["l2"].id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn bè",
        )
        assert first.kind == "created"
        dup = await words.create_custom_word(
            user_id=USER1,
            lesson_id=seed["l1"].id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn thân",
        )
        assert dup.kind == "duplicate_custom"
        assert dup.duplicate.old_custom_word.meaning == "bạn bè"
        assert dup.duplicate.new_meaning == "bạn thân"
        replaced = await words.create_custom_word(
            user_id=USER1,
            lesson_id=seed["l1"].id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn thân",
            custom_duplicate_choice="replace",
            meaning_choice="new",
        )
        assert replaced.kind == "replaced_custom"
        assert replaced.custom_word.meaning == "bạn thân"
        customs = await repos["custom_words"].list_by_user(USER1)
        assert len(customs) == 1  # vẫn 1 dòng, không tạo dòng thứ 2

        # 3. Từ Kho đã xóa mềm thì không tính là trùng (Đ18 d1).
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
        await words.soft_delete_word(word_id=takai.id, is_admin=True)
        created = await words.create_custom_word(
            user_id=USER1,
            lesson_id=seed["l2"].id,
            written_form="高い",
            reading="たかい",
            meaning="đắt",
        )
        assert created.kind == "created"
        assert created.custom_word is not None

        # 4. Trùng Kho bài khác → thành link, gộp tiến độ Đ4-a.
        sakura = await words.create_custom_word(
            user_id=USER1,
            lesson_id=seed["l2"].id,
            written_form="さくら",
            reading="さくら",
            meaning="hoa anh đào",
        )
        assert sakura.kind == "created"
        await svc["grading"].grade_custom_word(
            user_id=USER1,
            custom_word_id=sakura.custom_word.id,
            grade="good",
            difficulty=5.28,
            stability=3.17,
            now=utc(2026, 12, 9),
        )
        kho_sakura = Word(
            id=uuid.uuid4(),
            lesson_id=seed["l1"].id,
            written_form="さくら",
            reading="さくら",
            meaning="cây anh đào",
            created_at=utc(2026, 12, 1),
        )
        await repos["words"].add(kho_sakura)
        await session.commit()
        linked = await words.create_custom_word(
            user_id=USER1,
            lesson_id=seed["l2"].id,
            written_form="さくら",
            reading="さくら",
            meaning="hoa anh đào",
        )
        assert linked.kind == "linked"
        assert linked.word.id == kho_sakura.id
        assert linked.occurrence is None  # (A): user không chèn occurrence
        occ = await repos["occurrences"].get_by_lesson_and_word(
            seed["l2"].id, kho_sakura.id
        )
        assert occ is None
        progress = await repos["progress"].get_by_user_word(
            USER1, kho_sakura.id
        )
        assert progress is not None  # tiến độ gộp sang id từ Kho
        assert progress.custom_word_id is None
        assert float(progress.stability) == 3.17
        assert progress.mastery_level == "known"
        kept = await repos["custom_words"].get_by_user_pair(
            USER1, "さくら", "さくら"
        )
        assert kept is not None  # (A): dòng custom giữ lại làm link riêng
        assert kept.word_id == kho_sakura.id
        assert kept.meaning == "hoa anh đào"  # nghĩa riêng giữ nguyên (FE hiện nghĩa Kho theo Đ17)

        # 5. Từ tự tạo ở bài khác + trùng Kho bài khác nữa: thêm vào
        # bài đang tạo thì link ở cả 2 bài, tiến độ gộp 1 mối.
        from app.models import Lesson

        l3 = Lesson(
            id=uuid.uuid4(),
            course_id=seed["course"].id,
            name="L3 Katsudoo",
            lesson_number=3,
            book_type="Katsudoo",
        )
        await repos["lessons"].add(l3)
        await session.commit()
        hon = await words.create_custom_word(
            user_id=USER1,
            lesson_id=l3.id,
            written_form="ほん",
            reading="ほん",
            meaning="sách",
        )
        assert hon.kind == "created"
        await svc["grading"].grade_custom_word(
            user_id=USER1,
            custom_word_id=hon.custom_word.id,
            grade="good",
            difficulty=5.28,
            stability=3.17,
            now=utc(2026, 12, 9),
        )
        kho_hon = Word(
            id=uuid.uuid4(),
            lesson_id=seed["l1"].id,
            written_form="ほん",
            reading="ほん",
            meaning="quyển sách",
            created_at=utc(2026, 12, 1),
        )
        await repos["words"].add(kho_hon)
        await session.commit()
        linked2 = await words.create_custom_word(
            user_id=USER1,
            lesson_id=seed["l2"].id,
            written_form="ほん",
            reading="ほん",
            meaning="sách",
        )
        assert linked2.kind == "linked"
        assert linked2.word.id == kho_hon.id
        assert linked2.occurrence is None  # (A): user không chèn occurrence
        assert (
            await repos["occurrences"].get_by_lesson_and_word(
                seed["l2"].id, kho_hon.id
            )
            is None
        )  # không chèn occurrence ở bài đang tạo
        assert (
            await repos["occurrences"].get_by_lesson_and_word(
                l3.id, kho_hon.id
            )
            is None
        )  # không chèn occurrence ở bài của từ tự tạo cũ
        progress2 = await repos["progress"].get_by_user_word(
            USER1, kho_hon.id
        )
        assert progress2 is not None and progress2.custom_word_id is None
        kept_hon = await repos["custom_words"].get_by_user_pair(
            USER1, "ほん", "ほん"
        )
        assert kept_hon is not None  # (A): dòng custom giữ lại làm link riêng
        assert kept_hon.word_id == kho_hon.id

        # 6. Xóa mềm từ tự tạo rồi thêm lại cùng cặp → khôi phục dòng
        # cũ (giữ tiến độ), không chèn dòng mới (UNIQUE cấm).
        kaze = await words.create_custom_word(
            user_id=USER1,
            lesson_id=seed["l2"].id,
            written_form="かぜ",
            reading="かぜ",
            meaning="gió",
        )
        assert kaze.kind == "created"
        await svc["grading"].grade_custom_word(
            user_id=USER1,
            custom_word_id=kaze.custom_word.id,
            grade="good",
            difficulty=5.28,
            stability=3.17,
            now=utc(2026, 12, 9),
        )
        await words.soft_delete_custom_word(
            user_id=USER1, custom_word_id=kaze.custom_word.id
        )
        revived = await words.create_custom_word(
            user_id=USER1,
            lesson_id=seed["l2"].id,
            written_form="かぜ",
            reading="かぜ",
            meaning="cảm lạnh",
        )
        assert revived.kind == "restored"
        assert revived.custom_word.id == kaze.custom_word.id
        assert revived.custom_word.meaning == "cảm lạnh"
        kept = await repos["progress"].get_by_user_custom_word(
            USER1, kaze.custom_word.id
        )
        assert kept is not None and kept.mastery_level == "known"

    asyncio.run(_run_test(pg_uri, body))


def test_auth_register_login_refresh_real_db(pg_uri):
    """Auth end-to-end trên Postgres thật: đăng ký → xác minh email →
    đăng nhập → xoay refresh → đăng xuất (Đ7/Đ8/Đ9 — Đ6 xác minh
    email đảo lại 2026-12-10; đăng nhập CHẶN khi chưa xác minh)."""

    async def body(session):
        from app.services.errors import AuthenticationError

        repos, svc = _services(session)
        auth = svc["auth"]
        result = await auth.register(
            email="tich-hop@marubatsu.local",
            password="MatKhau123!",
            name="Tích hợp",
            consent=True,
            policy_version="2.0",
        )
        assert result.user_id is not None
        # Đăng ký gửi mail xác minh (Đ6 đảo lại).
        assert len(svc["mailer"].sent) == 1
        assert svc["mailer"].sent[0].kind == "verification"
        # Bằng chứng đồng ý lưu đủ 4 yếu tố trên Postgres thật.
        rows = await repos["consents"].list_by_user(result.user_id)
        assert len(rows) == 1
        assert rows[0].purpose
        assert rows[0].policy_version == "2.0"
        assert rows[0].consented_at is not None
        token = svc["mailer"].sent[0].token
        assert token is not None
        # Chưa xác minh thì đăng nhập bị chặn.
        with pytest.raises(AuthenticationError):
            await auth.login(
                email="tich-hop@marubatsu.local",
                password="MatKhau123!",
                device_label="pytest",
            )
        # Xác minh bằng link trong mail → đặt email_verified_at.
        verified = await auth.verify_email(token=token)
        assert verified.id == result.user_id
        assert verified.email_verified_at is not None
        login = await auth.login(
            email="tich-hop@marubatsu.local",
            password="MatKhau123!",
            device_label="pytest",
        )
        assert login.roles == ["user"] and login.access_token
        claims = auth.decode_access_token(token=login.access_token)
        assert claims.user_id == result.user_id
        # Xoay refresh: token mới sống; token cũ còn xoay tiếp được
        # trong 60 giây grace period (anh chốt 10/12 16:49).
        rotated = await auth.refresh(refresh_token=login.refresh_token)
        assert rotated.refresh_token != login.refresh_token
        graced = await auth.refresh(refresh_token=login.refresh_token)
        assert graced.refresh_token != rotated.refresh_token
        assert graced.refresh_token != login.refresh_token
        # Đăng xuất: refresh còn lại cũng chết.
        await auth.logout(refresh_token=graced.refresh_token)
        with pytest.raises(AuthenticationError):
            await auth.refresh(refresh_token=graced.refresh_token)

    asyncio.run(_run_test(pg_uri, body))


def test_auth_register_race_same_email_real_db(pg_uri):
    """2 lần đăng ký cùng email gần như đồng thời (2 session riêng)
    → 1 lần thành công, 1 lần 422 EmailTakenError — không có 500
    nào. Chốt chặn thật là unique ở DB + bắt IntegrityError trong
    register (review Bảo mật): kiểm tra trước rồi insert thì 2 lần
    đăng ký cùng lúc vẫn lọt cả hai."""

    async def body(session):
        from app.services.errors import EmailTakenError

        repos, svc = _services(session)
        auth = svc["auth"]
        # Phiên thứ 2 (session riêng) trên cùng DB.
        from sqlalchemy.ext.asyncio import (
            AsyncSession,
            async_sessionmaker,
            create_async_engine,
        )

        engine2 = create_async_engine(pg_uri)
        maker2 = async_sessionmaker(
            engine2, class_=AsyncSession, expire_on_commit=False
        )
        session2 = maker2()
        try:
            _, svc2 = _services(session2)
            auth2 = svc2["auth"]
            results = await asyncio.gather(
                auth.register(
                    email="dua@marubatsu.local",
                    password="MatKhau123!",
                    name="Một",
                    consent=True,
                ),
                auth2.register(
                    email="dua@marubatsu.local",
                    password="MatKhau123!",
                    name="Hai",
                    consent=True,
                ),
                return_exceptions=True,
            )
            ok = [r for r in results if not isinstance(r, Exception)]
            err = [r for r in results if isinstance(r, Exception)]
            assert len(ok) == 1
            assert ok[0].user_id is not None
            assert len(err) == 1
            assert isinstance(err[0], EmailTakenError)
            assert str(err[0]) == "Email đã được sử dụng."
            # Chỉ 1 user được tạo (không có user trùng nào lọt).
            assert (await repos["users"].count()) == 1
        finally:
            await session2.close()
            await engine2.dispose()

    asyncio.run(_run_test(pg_uri, body))


def test_auth_refresh_grace_concurrent_real_db(pg_uri):
    """Grace period trên Postgres thật: 2 refresh cùng lúc bằng 1
    token cũ đều 200 (khóa dòng + grace, anh chốt 10/12 16:49)."""

    async def body(session):
        from app.services.errors import AuthenticationError

        repos, svc = _services(session)
        auth = svc["auth"]
        await auth.register(
            email="grace-dong-thoi@marubatsu.local",
            password="MatKhau123!",
            name="Grace",
            consent=True,
        )
        token = svc["mailer"].sent[-1].token
        assert token is not None
        await auth.verify_email(token=token)
        login = await auth.login(
            email="grace-dong-thoi@marubatsu.local",
            password="Matkhau123",
            device_label="pytest",
        )
        # Phiên thứ 2 (session riêng) trên cùng DB để refresh đồng thời.
        from sqlalchemy.ext.asyncio import (
            AsyncSession,
            async_sessionmaker,
            create_async_engine,
        )

        engine2 = create_async_engine(pg_uri)
        maker2 = async_sessionmaker(
            engine2, class_=AsyncSession, expire_on_commit=False
        )
        session2 = maker2()
        try:
            _, svc2 = _services(session2)
            auth2 = svc2["auth"]
            first, second = await asyncio.gather(
                auth.refresh(refresh_token=login.refresh_token),
                auth2.refresh(refresh_token=login.refresh_token),
            )
            assert first.refresh_token != login.refresh_token
            assert second.refresh_token != login.refresh_token
            assert first.refresh_token != second.refresh_token
            # Cả 2 token mới đều dùng được (một là current, một là
            # previous còn trong grace).
            third = await auth.refresh(refresh_token=first.refresh_token)
            fourth = await auth.refresh(refresh_token=second.refresh_token)
            assert third.refresh_token != first.refresh_token
            assert fourth.refresh_token != second.refresh_token
        finally:
            await session2.close()
            await engine2.dispose()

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
            password="MatKhau123!",
            name="Quên",
            consent=True,
        )
        token = svc["mailer"].sent[-1].token
        assert token is not None
        await auth.verify_email(token=token)
        login = await auth.login(
            email="quen@marubatsu.local", password="MatKhau123!"
        )
        await auth.request_password_reset(email="quen@marubatsu.local")
        reset_token = svc["mailer"].sent[-1].token
        await auth.reset_password(
            token=reset_token, new_password="MatKhauMoi123!"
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
                email="quen@marubatsu.local", password="MatKhau123!"
            )
        # Link reset chỉ dùng 1 lần.
        with pytest.raises(AuthenticationError):
            await auth.reset_password(
                token=reset_token, new_password="MatKhauMoi123!"
            )

    asyncio.run(_run_test(pg_uri, body))

def test_study_state_custom_word_real_db(pg_uri):
    """State học lưu được từ tự tạo làm current_word_id (Postgres
    thật): deck §4.2 gồm cả từ tự tạo, nên current_word_id không
    thể chỉ FK sang words.id — lưu từ tự tạo đang học phải được.
    Sau đăng nhập, /sync/full trả lại state để tải khi reload."""

    async def body(session):
        repos, svc = _services(session)
        seed = await _seed(session, repos)
        custom = await svc["words"].create_custom_word(
            user_id=USER1,
            lesson_id=seed["l2"].id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn bè",
        )
        assert custom.kind == "created"
        state = await svc["study_state"].save_state(
            USER1,
            "A1-1/L2 Rikai",
            current_word_id=custom.custom_word.id,
            checkpoint={
                "id": str(custom.custom_word.id),
                "course": "A1-1",
                "lesson": "L2 Rikai",
            },
            write_mode="guide",
            sound_on=True,
        )
        assert state.current_word_id == custom.custom_word.id
        again = await svc["study_state"].get_state(USER1, "A1-1/L2 Rikai")
        assert again is not None
        assert again.current_word_id == custom.custom_word.id
        assert again.checkpoint["lesson"] == "L2 Rikai"
        # Đồng bộ full sau đăng nhập trả lại state (Đ26).
        full = await svc["sync"].get_full_catalog(user_id=USER1)
        assert any(
            s.scope_key == "A1-1/L2 Rikai" for s in full.study_states
        )

    asyncio.run(_run_test(pg_uri, body))


def test_cache_delta_v5_migration_and_version_real_db(pg_uri):
    """Cache-delta V5 trên Postgres thật: migration áp được, backfill
    đúng, version nhích sau khi admin sửa (ngữ pháp + từ)."""

    async def body(session):
        from sqlalchemy import text

        from alembic import command
        from alembic.config import Config

        repos, svc = _services(session)
        seed = await _seed(session, repos)
        # 1. V5 đã áp (fixture upgrade head): 4 bảng có cột edited_at.
        cols = (
            await session.execute(
                text(
                    "SELECT table_name FROM information_schema.columns "
                    "WHERE column_name = 'edited_at' AND table_name IN "
                    "('courses', 'lessons', 'grammar_points', "
                    "'word_occurrences')"
                )
            )
        ).scalars().all()
        assert sorted(cols) == [
            "courses",
            "grammar_points",
            "lessons",
            "word_occurrences",
        ]
        v0 = await svc["sync"].get_versions()
        assert v0.words.version == utc(2026, 12, 1)
        assert v0.words.count == 1
        assert v0.grammar_points.count == 0

        # 2. Backfill: hạ về V4, chèn dòng bằng SQL thô (không có cột
        # edited_at), nâng lại head — edited_at phải được lấp đầy.
        # Alembic env async tự gọi asyncio.run() nên phải chạy ở
        # thread riêng (trong body đã có event loop đang chạy).
        # Commit trước để nhả ACCESS SHARE lock của session — không
        # thì DDL DROP COLUMN của downgrade chờ lock mãi.
        import asyncio

        await session.commit()
        await asyncio.to_thread(
            command.downgrade, Config("alembic.ini"), "ccca12db580e"
        )
        raw_course = uuid.uuid4()
        raw_lesson = uuid.uuid4()
        raw_word = uuid.uuid4()
        raw_occ = uuid.uuid4()
        raw_grammar = f"g-{uuid.uuid4()}"
        await session.execute(
            text(
                "INSERT INTO courses (id, code, name) "
                "VALUES (:id, 'A9-9', 'Khóa raw')"
            ),
            {"id": raw_course},
        )
        await session.execute(
            text(
                "INSERT INTO lessons (id, course_id, name, "
                "lesson_number, book_type) VALUES (:id, :cid, "
                "'L9 Katsudoo', 9, 'Katsudoo')"
            ),
            {"id": raw_lesson, "cid": raw_course},
        )
        await session.execute(
            text(
                "INSERT INTO words (id, lesson_id, written_form, "
                "reading, meaning) VALUES (:id, :lid, 'あたらしい', "
                "'あたらしい', 'mới')"
            ),
            {"id": raw_word, "lid": raw_lesson},
        )
        await session.execute(
            text(
                "INSERT INTO word_occurrences (id, lesson_id, word_id) "
                "VALUES (:id, :lid, :wid)"
            ),
            {"id": raw_occ, "lid": raw_lesson, "wid": raw_word},
        )
        await session.execute(
            text(
                "INSERT INTO grammar_points (id, lesson_id, title, "
                "pattern, usage, examples) VALUES (:id, :lid, 'raw', "
                "'〜', 'dùng', CAST('[]' AS jsonb))"
            ),
            {"id": raw_grammar, "lid": raw_lesson},
        )
        await session.commit()
        await asyncio.to_thread(
            command.upgrade, Config("alembic.ini"), "head"
        )
        for table, pk in (
            ("courses", raw_course),
            ("lessons", raw_lesson),
            ("word_occurrences", raw_occ),
        ):
            filled = (
                await session.execute(
                    text(
                        f"SELECT edited_at FROM {table} WHERE id = :id"
                    ),
                    {"id": pk},
                )
            ).scalar_one()
            assert filled is not None, f"backfill {table} rỗng"
        filled_g = (
            await session.execute(
                text(
                    "SELECT edited_at FROM grammar_points WHERE id = :id"
                ),
                {"id": raw_grammar},
            )
        ).scalar_one()
        assert filled_g is not None
        v1 = await svc["sync"].get_versions()
        assert v1.courses.count == 2
        assert v1.lessons.count == 3
        assert v1.words.count == 2
        assert v1.occurrences.count == 3
        assert v1.grammar_points.count == 1
        assert v1.grammar_points.version is not None
        from app.services.catalog_versions import EPOCH

        assert v1.grammar_points.version > EPOCH
        assert v1.courses.version > EPOCH

        # 3. Version nhích sau khi admin sửa từ (phần tạo ngữ pháp
        # qua Admin CRUD chưa có trên dev — kiểm riêng khi Admin lên).
        await svc["words"].update_kho_word(
            word_id=seed["word"].id,
            written_form="あかるい",
            reading="あかるい",
            meaning="sáng, tươi sáng (sửa)",
            is_admin=True,
        )
        await session.commit()
        v2 = await svc["sync"].get_versions()
        assert v2.words.version > v1.words.version
        assert v2.words.count == 2
        # Nhóm không sửa thì đứng yên.
        assert v2.courses == v1.courses
        assert v2.lessons == v1.lessons
        assert v2.occurrences == v1.occurrences

    asyncio.run(_run_test(pg_uri, body))


def test_hard_delete_word_with_character_links_real_db(pg_uri):
    """Xóa hẳn từ Kho có word_characters links trên Postgres thật:
    không được 500. Hồi quy — thiếu cascade trên
    Word.character_links làm SQLAlchemy thử blank FK `word_id`
    (là PK của word_characters) khi xóa từ → AssertionError
    (DELETE /kho/words lỗi 500; test fake không bắt được vì fake
    hard_delete chỉ xóa khỏi dict)."""

    async def body(session):
        from app.models import WordCharacter, WrittenCharacter

        repos, svc = _services(session)
        seed = await _seed(session, repos)
        word = seed["word"]
        char = WrittenCharacter(
            id=uuid.uuid4(), character="明",
            character_type="kanji", stroke_data={},
        )
        await repos["characters"].add(char)
        await repos["word_characters"].add(
            WordCharacter(word_id=word.id, character_id=char.id,
                          position_in_word=0)
        )
        await session.commit()
        # Nạp kèm links như _hard_delete_word_rows làm (selectinload)
        # để tái hiện đúng đường lỗi cũ.
        loaded = await repos["words"].get_by_id_with_includes(
            word.id, "progress_rows", "character_links",
            include_deleted=True,
        )
        assert len(loaded.character_links) == 1
        await svc["words"].delete_word_from_kho(
            word_id=word.id, is_admin=True
        )
        await session.commit()
        assert await repos["words"].get_by_id(
            word.id, include_deleted=True) is None
        assert await repos["occurrences"].list_by_word(word.id) == []
        assert await repos["word_characters"].list_by_word(word.id) == []

    asyncio.run(_run_test(pg_uri, body))


def test_email_verify_backfill_v7_real_db(pg_uri):
    """Backfill V7 trên Postgres thật: user đã có từ trước (chưa có
    mốc xác minh) được đánh dấu đã xác minh khi nâng lên V7, để
    cổng đăng nhập không khóa tài khoản cũ (Đ6 đảo lại + anh chốt
    16:53)."""

    async def body(session):
        import asyncio
        import uuid

        from sqlalchemy import text

        from alembic import command
        from alembic.config import Config

        # Hạ về V6, chèn user cũ bằng SQL thô (email_verified_at NULL
        # như tài khoản đăng ký lúc Đ6 còn bỏ), nâng lại head — mốc
        # xác minh phải được lấp bằng created_at của chính user đó.
        # (Alembic env async tự gọi asyncio.run() nên chạy ở thread
        # riêng; commit trước để nhả lock của session.)
        await session.commit()
        await asyncio.to_thread(
            command.downgrade, Config("alembic.ini"), "46bab03c1ecf"
        )
        old_user = uuid.uuid4()
        await session.execute(
            text(
                "INSERT INTO users (id, email, password_hash, role, "
                "email_verified_at, name, created_at) VALUES "
                "(:id, 'cu@marubatsu.local', "
                "REPEAT('x', 60), 'user', NULL, 'Cu', "
                "'2026-11-01 00:00:00+00')"
            ),
            {"id": old_user},
        )
        await session.commit()
        await asyncio.to_thread(
            command.upgrade, Config("alembic.ini"), "head"
        )
        filled = (
            await session.execute(
                text(
                    "SELECT email_verified_at FROM users WHERE id = :id"
                ),
                {"id": old_user},
            )
        ).scalar_one()
        assert filled is not None, "backfill V7 không đặt mốc xác minh"
        # Mốc lấy theo created_at của user (không phải now()).
        assert filled.strftime("%Y-%m-%d") == "2026-11-01"

    asyncio.run(_run_test(pg_uri, body))


def test_q2_v10_creator_is_public_migration_real_db(pg_uri):
    """Q2 cache server (V10) trên Postgres thật: migration thêm
    creator_id + is_public cho 8 bảng Kho, backfill đúng (admin đầu
    tiên + is_public=true), custom_words KHÔNG có 2 cột, downgrade →
    upgrade lại được."""

    async def body(session):
        import asyncio
        import uuid

        from sqlalchemy import text

        from alembic import command
        from alembic.config import Config

        kho_tables = (
            "courses",
            "lessons",
            "words",
            "word_occurrences",
            "grammar_points",
            "written_characters",
            "kanji",
            "grammar_foundations",
        )

        # 1. Ở head: 8 bảng Kho có đủ 2 cột; custom_words KHÔNG có.
        for col in ("creator_id", "is_public"):
            cols = (
                await session.execute(
                    text(
                        "SELECT table_name FROM information_schema.columns "
                        "WHERE column_name = :col AND table_name IN "
                        "('courses', 'lessons', 'words', "
                        "'word_occurrences', 'grammar_points', "
                        "'written_characters', 'kanji', "
                        "'grammar_foundations')"
                    ),
                    {"col": col},
                )
            ).scalars().all()
            assert sorted(cols) == sorted(kho_tables), f"thiếu cột {col}"
        no_cols = (
            await session.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'custom_words' AND column_name "
                    "IN ('creator_id', 'is_public')"
                )
            )
        ).scalars().all()
        assert no_cols == [], "custom_words không được có 2 cột"

        # 2. Tạo admin + seed dữ liệu mẫu ở head, rồi hạ về V9, chèn
        # dòng Kho thô bằng SQL (chưa có 2 cột), nâng lại head —
        # backfill phải đặt creator_id = admin + is_public = true.
        from app.models import User

        repos, svc = _services(session)
        admin = User(
            id=uuid.uuid4(),
            email="admin@marubatsu.local",
            username="admin_user",
            password_hash="x" * 60,
            name="Admin",
            role="admin",
        )
        await repos["users"].add(admin)
        seed = await _seed(session, repos)
        await session.commit()
        await asyncio.to_thread(
            command.downgrade, Config("alembic.ini"), "d149cdb57a1c"
        )
        raw_course = uuid.uuid4()
        raw_lesson = uuid.uuid4()
        raw_word = uuid.uuid4()
        raw_occ = uuid.uuid4()
        raw_grammar = f"g-{uuid.uuid4()}"
        raw_char = uuid.uuid4()
        raw_kanji = uuid.uuid4()
        raw_foundation = uuid.uuid4()
        await session.execute(
            text(
                "INSERT INTO courses (id, code, name) "
                "VALUES (:id, 'A9-9', 'Khóa raw')"
            ),
            {"id": raw_course},
        )
        await session.execute(
            text(
                "INSERT INTO lessons (id, course_id, name, "
                "lesson_number, book_type) VALUES (:id, :cid, "
                "'L9 Katsudoo', 9, 'Katsudoo')"
            ),
            {"id": raw_lesson, "cid": raw_course},
        )
        await session.execute(
            text(
                "INSERT INTO words (id, lesson_id, written_form, "
                "reading, meaning) VALUES (:id, :lid, 'あたらしい', "
                "'あたらしい', 'mới')"
            ),
            {"id": raw_word, "lid": raw_lesson},
        )
        await session.execute(
            text(
                "INSERT INTO word_occurrences (id, lesson_id, word_id) "
                "VALUES (:id, :lid, :wid)"
            ),
            {"id": raw_occ, "lid": raw_lesson, "wid": raw_word},
        )
        await session.execute(
            text(
                "INSERT INTO grammar_points (id, lesson_id, title, "
                "pattern, usage, examples) VALUES (:id, :lid, 'raw', "
                "'〜', 'dùng', CAST('[]' AS jsonb))"
            ),
            {"id": raw_grammar, "lid": raw_lesson},
        )
        await session.execute(
            text(
                "INSERT INTO written_characters (id, character, "
                "character_type, stroke_data) VALUES (:id, '新', "
                "'kanji', CAST('{}' AS jsonb))"
            ),
            {"id": raw_char},
        )
        await session.execute(
            text(
                "INSERT INTO kanji (id, character) VALUES (:id, '新')"
            ),
            {"id": raw_kanji},
        )
        await session.execute(
            text(
                "INSERT INTO grammar_foundations (id, topic, content) "
                "VALUES (:id, 'raw', 'nội dung raw')"
            ),
            {"id": raw_foundation},
        )
        await session.commit()
        await asyncio.to_thread(
            command.upgrade, Config("alembic.ini"), "head"
        )
        for table, pk in (
            ("courses", raw_course),
            ("lessons", raw_lesson),
            ("words", raw_word),
            ("word_occurrences", raw_occ),
            ("grammar_points", raw_grammar),
            ("written_characters", raw_char),
            ("kanji", raw_kanji),
            ("grammar_foundations", raw_foundation),
        ):
            creator, public = (
                await session.execute(
                    text(
                        f"SELECT creator_id, is_public FROM {table} "
                        "WHERE id = :id"
                    ),
                    {"id": pk},
                )
            ).one()
            assert creator == admin.id, f"backfill {table} sai creator"
            assert public is True, f"backfill {table} sai is_public"
        # Dòng seed ở head cũng được backfill (cột bị hạ rồi nâng lại).
        creator, public = (
            await session.execute(
                text(
                    "SELECT creator_id, is_public FROM words "
                    "WHERE id = :id"
                ),
                {"id": seed["word"].id},
            )
        ).one()
        assert creator == admin.id
        assert public is True

        # 3. Mức service trên Postgres thật: từ nháp không vào
        # catalog công khai; bật lại công khai thì vào.
        await session.execute(
            text("UPDATE words SET is_public = false WHERE id = :id"),
            {"id": seed["word"].id},
        )
        await session.commit()
        full = await svc["catalog"].get_full_catalog()
        assert seed["word"].id not in {row.id for row in full.words}
        assert full.versions.words.count == 1  # chỉ còn từ raw
        await session.execute(
            text("UPDATE words SET is_public = true WHERE id = :id"),
            {"id": seed["word"].id},
        )
        await session.commit()
        full2 = await svc["catalog"].get_full_catalog()
        assert seed["word"].id in {row.id for row in full2.words}
        assert full2.versions.words.count == 2

    asyncio.run(_run_test(pg_uri, body))


def test_v11_edited_at_kanji_foundations_migration_real_db(pg_uri):
    """Q8 cache server (V11) trên Postgres thật: migration thêm
    edited_at cho kanji + grammar_foundations, backfill bằng một
    thời điểm migration duy nhất cho cả 2 bảng (như V5),
    downgrade → upgrade lại được, đúng 1 head, version 2 nhóm nhích
    theo edited_at.

    Lưu ý V12 + (A): head nay là V22 kanji stroke_data (b6332c59e8d0), không còn V11/V12;
    written_characters ĐÃ có cột edited_at từ V12 nên kiểm tra
    "không có cột" cũ ở đây đã bỏ (xem test V12 bên dưới)."""

    async def body(session):
        import asyncio
        import uuid
        from datetime import timedelta

        from sqlalchemy import text

        from alembic import command
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        # 1. Ở head: đúng 1 head duy nhất (chuỗi migration dài dần
        # theo thời gian nên không khóa cứng revision cụ thể);
        # 2 bảng có cột edited_at.
        heads = ScriptDirectory.from_config(
            Config("alembic.ini")
        ).get_heads()
        assert len(heads) == 1, f"head sai: {heads}"
        cols = (
            await session.execute(
                text(
                    "SELECT table_name FROM information_schema.columns "
                    "WHERE column_name = 'edited_at' AND table_name IN "
                    "('kanji', 'grammar_foundations')"
                )
            )
        ).scalars().all()
        assert sorted(cols) == ["grammar_foundations", "kanji"]

        # 2. Hạ về V10, chèn dòng thô (chưa có edited_at), nâng lại
        # head — backfill phải đặt edited_at cho cả 2 dòng, và 2
        # dòng cùng một thời điểm migration (như V5).
        await asyncio.to_thread(
            command.downgrade, Config("alembic.ini"), "ce0658122233"
        )
        raw_kanji = uuid.uuid4()
        raw_foundation = uuid.uuid4()
        await session.execute(
            text("INSERT INTO kanji (id, character) VALUES (:id, '水')"),
            {"id": raw_kanji},
        )
        await session.execute(
            text(
                "INSERT INTO grammar_foundations (id, topic, content) "
                "VALUES (:id, 'raw', 'nội dung raw')"
            ),
            {"id": raw_foundation},
        )
        await session.commit()
        await asyncio.to_thread(
            command.upgrade, Config("alembic.ini"), "head"
        )
        ts_kanji = (
            await session.execute(
                text("SELECT edited_at FROM kanji WHERE id = :id"),
                {"id": raw_kanji},
            )
        ).scalar_one()
        ts_found = (
            await session.execute(
                text(
                    "SELECT edited_at FROM grammar_foundations "
                    "WHERE id = :id"
                ),
                {"id": raw_foundation},
            )
        ).scalar_one()
        assert ts_kanji is not None, "backfill kanji không đặt edited_at"
        assert ts_found is not None, "backfill foundations không đặt edited_at"
        # V22 backfill stroke_data đóng dấu lại edited_at của kanji
        # bằng clock_timestamp() khi upgrade tới head nên mốc kanji
        # >= mốc foundations (trước V22 hai mốc bằng nhau — cùng
        # thời điểm backfill V11).
        assert ts_kanji >= ts_found, (
            "edited_at kanji phải >= foundations sau backfill V11/V22"
        )

        # 3. Mức service trên Postgres thật: version 2 nhóm = mốc
        # backfill, count = 1; sửa edited_at của 1 dòng thì chỉ
        # version nhóm đó nhích (nhóm kia đứng yên).
        repos, svc = _services(session)
        versions = await svc["sync"].get_versions()
        assert versions.kanji.version == ts_kanji
        assert versions.kanji.count == 1
        assert versions.foundations.version == ts_found
        assert versions.foundations.count == 1
        assert versions.catalog_version == ts_kanji
        newer = ts_kanji + timedelta(days=1)
        await session.execute(
            text("UPDATE kanji SET edited_at = :ts WHERE id = :id"),
            {"ts": newer, "id": raw_kanji},
        )
        await session.commit()
        versions2 = await svc["sync"].get_versions()
        assert versions2.kanji.version == newer
        assert versions2.foundations.version == ts_found
        assert versions2.catalog_version == newer

    asyncio.run(_run_test(pg_uri, body))


def test_v12_edited_at_written_characters_migration_real_db(pg_uri):
    """V12 cache server (khuyến nghị (ii)) trên Postgres thật:
    migration thêm edited_at cho written_characters, backfill bằng
    một thời điểm migration duy nhất cho mọi dòng hiện có (như V5,
    V11), downgrade → upgrade lại được, đúng 1 head, version
    nhóm written_characters nhích theo edited_at.

    Lưu ý (A): head nay là V22 kanji stroke_data (b6332c59e8d0), không còn V12 (V13
    thêm word_id cho custom_words, không đụng written_characters)."""

    async def body(session):
        import asyncio
        import uuid
        from datetime import timedelta

        from sqlalchemy import text

        from alembic import command
        from alembic.config import Config
        from alembic.script import ScriptDirectory

        # 1. Ở head: đúng 1 head duy nhất (không khóa cứng revision
        # cụ thể); bảng có cột edited_at.
        heads = ScriptDirectory.from_config(
            Config("alembic.ini")
        ).get_heads()
        assert len(heads) == 1, f"head sai: {heads}"
        cols = (
            await session.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'written_characters' AND "
                    "column_name = 'edited_at'"
                )
            )
        ).scalars().all()
        assert cols == ["edited_at"]

        # 2. Hạ về V11, chèn dòng thô (chưa có edited_at), nâng lại
        # head — backfill phải đặt edited_at cho dòng đó.
        await asyncio.to_thread(
            command.downgrade, Config("alembic.ini"), "52ff3abba15b"
        )
        raw_char = uuid.uuid4()
        await session.execute(
            text(
                "INSERT INTO written_characters "
                "(id, character, character_type, stroke_data) "
                "VALUES (:id, '水', 'kanji', '{}'::jsonb)"
            ),
            {"id": raw_char},
        )
        await session.commit()
        await asyncio.to_thread(
            command.upgrade, Config("alembic.ini"), "head"
        )
        ts_char = (
            await session.execute(
                text(
                    "SELECT edited_at FROM written_characters "
                    "WHERE id = :id"
                ),
                {"id": raw_char},
            )
        ).scalar_one()
        assert ts_char is not None, "backfill không đặt edited_at"

        # 3. Mức service trên Postgres thật: version nhóm = mốc
        # backfill, count = 1; sửa edited_at của dòng thì chỉ version
        # nhóm đó nhích (các nhóm khác vẫn epoch/0).
        repos, svc = _services(session)
        versions = await svc["sync"].get_versions()
        assert versions.written_characters.version == ts_char
        assert versions.written_characters.count == 1
        assert versions.catalog_version == ts_char
        newer = ts_char + timedelta(days=1)
        await session.execute(
            text(
                "UPDATE written_characters SET edited_at = :ts "
                "WHERE id = :id"
            ),
            {"ts": newer, "id": raw_char},
        )
        await session.commit()
        versions2 = await svc["sync"].get_versions()
        assert versions2.written_characters.version == newer
        assert versions2.catalog_version == newer

    asyncio.run(_run_test(pg_uri, body))
