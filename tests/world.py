"""Dựng thế giới giả cho test service — Marubatsu.

Khóa/bài/từ mẫu theo đúng thứ tự L2 (A1-1 → A2-3 → A2-4, số bài,
Katsudoo trước Rikai) để kiểm chứng bầu cử.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Callable

from app.models import (
    Course,
    CustomWord,
    Feedback,
    GrammarFoundation,
    GrammarPoint,
    LearningProgress,
    Lesson,
    UserStudyState,
    Word,
    WordCharacter,
    WordOccurrence,
    WrittenCharacter,
)
from app.services.auth import (
    DefaultAuthService,
    DevMailer,
    LoginAttemptTracker,
)
from app.services.catalog import DefaultCatalogService
from app.services.feedback import DefaultFeedbackService
from app.services.grading import DefaultGradingService
from app.services.study_state import DefaultStudyStateService
from app.services.sync import DefaultSyncService
from app.services.words import DefaultWordService
from tests.fakes import (
    FakeCourseRepository,
    FakeCustomWordRepository,
    FakeFeedbackRepository,
    FakeGradeHistoryRepository,
    FakeGrammarFoundationRepository,
    FakeGrammarPointRepository,
    FakeKanjiRepository,
    FakeLearningProgressRepository,
    FakeLessonRepository,
    FakeRefreshTokenRepository,
    FakeSession,
    FakeStore,
    FakeUserConsentRepository,
    FakeUserRepository,
    FakeUserStudyStateRepository,
    FakeWordCharacterRepository,
    FakeWordKanjiRepository,
    FakeWordOccurrenceRepository,
    FakeWordRepository,
    FakeWrittenCharacterRepository,
)

TEST_SECRET_KEY = "test-secret-key-for-marubatsu-01"

USER1 = uuid.uuid4()
USER2 = uuid.uuid4()


def run(coro):
    """Chạy coroutine trong test đồng bộ (không cần pytest-asyncio)."""
    return asyncio.run(coro)


def utc(year: int, month: int, day: int) -> datetime:
    return datetime(year, month, day, tzinfo=timezone.utc)


class World:
    """Store + repos + services + entity mẫu."""

    def __init__(self) -> None:
        self.store = FakeStore()
        self.session = FakeSession(self.store)
        self.courses = FakeCourseRepository(self.store)
        self.lessons = FakeLessonRepository(self.store)
        self.words = FakeWordRepository(self.store)
        self.occurrences = FakeWordOccurrenceRepository(self.store)
        self.grammar_points = FakeGrammarPointRepository(self.store)
        self.kanji = FakeKanjiRepository(self.store)
        self.foundations = FakeGrammarFoundationRepository(self.store)
        self.characters = FakeWrittenCharacterRepository(self.store)
        self.word_characters = FakeWordCharacterRepository(self.store)
        self.word_kanji = FakeWordKanjiRepository(self.store)
        self.custom_words = FakeCustomWordRepository(self.store)
        self.progress = FakeLearningProgressRepository(self.store)
        self.grade_history = FakeGradeHistoryRepository(self.store)
        self.study_states = FakeUserStudyStateRepository(self.store)
        self.users = FakeUserRepository(self.store)
        self.refresh_tokens = FakeRefreshTokenRepository(self.store)
        self.feedbacks = FakeFeedbackRepository(self.store)
        self.consents = FakeUserConsentRepository(self.store)
        self.mailer = DevMailer()
        self.attempts = LoginAttemptTracker()
        self.auth = DefaultAuthService(
            self.session,
            users=self.users,
            custom_words=self.custom_words,
            progress=self.progress,
            study_states=self.study_states,
            refresh_tokens=self.refresh_tokens,
            consents=self.consents,
            mailer=self.mailer,
            secret_key=TEST_SECRET_KEY,
            attempts=self.attempts,
        )

        self.catalog = DefaultCatalogService(
            self.session,
            courses=self.courses,
            lessons=self.lessons,
            words=self.words,
            occurrences=self.occurrences,
            grammar_points=self.grammar_points,
            kanji=self.kanji,
            foundations=self.foundations,
            characters=self.characters,
            word_characters=self.word_characters,
        )
        self.grading = DefaultGradingService(
            self.session,
            progress=self.progress,
            words=self.words,
            custom_words=self.custom_words,
            grade_history=self.grade_history,
        )
        self.words_svc = DefaultWordService(
            self.session,
            words=self.words,
            occurrences=self.occurrences,
            lessons=self.lessons,
            courses=self.courses,
            custom_words=self.custom_words,
            progress=self.progress,
            study_states=self.study_states,
            word_characters=self.word_characters,
            word_kanji=self.word_kanji,
        )
        self.study_state = DefaultStudyStateService(
            self.session,
            study_states=self.study_states,
            courses=self.courses,
            lessons=self.lessons,
        )
        self.feedback_svc = DefaultFeedbackService(
            self.session, feedbacks=self.feedbacks
        )
        self.sync = DefaultSyncService(
            self.session,
            courses=self.courses,
            lessons=self.lessons,
            words=self.words,
            occurrences=self.occurrences,
            grammar_points=self.grammar_points,
            kanji=self.kanji,
            foundations=self.foundations,
            characters=self.characters,
            custom_words=self.custom_words,
            progress=self.progress,
            study_states=self.study_states,
            grade_history=self.grade_history,
        )

    # -- Ghi trực tiếp vào store (dựng dữ liệu mẫu) -------------------

    def put(self, entity):
        table = self.store.table(type(entity))
        table[self.store.pk(entity)] = entity
        return entity

    def course(self, code: str) -> Course:
        return self.put(
            Course(id=uuid.uuid4(), code=code, name=f"Khóa {code}")
        )

    def lesson(
        self, course: Course, name: str, number: int, book_type: str
    ) -> Lesson:
        return self.put(
            Lesson(
                id=uuid.uuid4(),
                course_id=course.id,
                name=name,
                lesson_number=number,
                book_type=book_type,
            )
        )

    def word(
        self,
        lesson: Lesson,
        written_form: str,
        reading: str,
        meaning: str | None = None,
        *,
        created_at: datetime | None = None,
        edited_at: datetime | None = None,
    ) -> Word:
        return self.put(
            Word(
                id=uuid.uuid4(),
                lesson_id=lesson.id,
                written_form=written_form,
                reading=reading,
                meaning=meaning,
                created_at=created_at or utc(2026, 12, 1),
                edited_at=edited_at,
            )
        )

    def occurrence(self, lesson: Lesson, word: Word) -> WordOccurrence:
        return self.put(
            WordOccurrence(
                id=uuid.uuid4(), lesson_id=lesson.id, word_id=word.id
            )
        )

    def custom_word(
        self,
        user_id,
        lesson: Lesson,
        written_form: str,
        reading: str,
        meaning: str | None = None,
        *,
        created_at: datetime | None = None,
    ) -> CustomWord:
        return self.put(
            CustomWord(
                id=uuid.uuid4(),
                user_id=user_id,
                lesson_id=lesson.id,
                written_form=written_form,
                reading=reading,
                meaning=meaning,
                created_at=created_at or utc(2026, 12, 1),
            )
        )

    def progress_row(
        self,
        user_id,
        *,
        word: Word | None = None,
        custom_word: CustomWord | None = None,
        mastery_level: str = "known",
        last_marked_at: datetime | None = None,
        reps: int = 1,
        difficulty: float = 5.0,
        stability: float = 3.0,
        ever_known: bool = True,
    ) -> LearningProgress:
        return self.put(
            LearningProgress(
                id=uuid.uuid4(),
                user_id=user_id,
                word_id=word.id if word else None,
                custom_word_id=custom_word.id if custom_word else None,
                mastery_level=mastery_level,
                last_marked_at=last_marked_at or utc(2026, 12, 5),
                reps=reps,
                difficulty=difficulty,
                stability=stability,
                ever_known=ever_known,
            )
        )

    def put_study_state(
        self,
        user_id,
        scope_key: str,
        *,
        current_word_id=None,
        checkpoint=None,
        updated_at: datetime | None = None,
    ) -> UserStudyState:
        return self.put(
            UserStudyState(
                user_id=user_id,
                scope_key=scope_key,
                current_word_id=current_word_id,
                checkpoint=checkpoint,
                updated_at=updated_at or utc(2026, 12, 5),
            )
        )

    def grammar_point(self, lesson: Lesson, title: str) -> GrammarPoint:
        return self.put(
            GrammarPoint(
                id=f"g-{uuid.uuid4()}",
                lesson_id=lesson.id,
                course_id=lesson.course_id,
                title=title,
                pattern="〜",
                usage="dùng khi ...",
                examples=[],
            )
        )

    def foundation(
        self,
        topic: str = "nhóm động từ",
        content: str = "nội dung kiến thức nền",
        example: str | None = None,
    ) -> GrammarFoundation:
        return self.put(
            GrammarFoundation(
                id=uuid.uuid4(),
                topic=topic,
                content=content,
                example=example,
                is_deleted=False,
            )
        )

    def character(
        self, char: str, character_type: str
    ) -> WrittenCharacter:
        return self.put(
            WrittenCharacter(
                id=uuid.uuid4(),
                character=char,
                character_type=character_type,
                stroke_data={"p": [], "m": [[]]},
            )
        )

    def word_character(
        self, word: Word, character: WrittenCharacter, position: int
    ) -> WordCharacter:
        return self.put(
            WordCharacter(
                word_id=word.id,
                character_id=character.id,
                position_in_word=position,
            )
        )


    def feedback(
        self,
        user_id,
        *,
        type: str = "bug",
        content: str = "lỗi",
        status: str = "new",
        admin_reply: str | None = None,
        created_at: datetime | None = None,
    ) -> Feedback:
        return self.put(
            Feedback(
                id=uuid.uuid4(),
                user_id=user_id,
                type=type,
                content=content,
                status=status,
                admin_reply=admin_reply,
                created_at=created_at or utc(2026, 12, 5),
                updated_at=created_at or utc(2026, 12, 5),
            )
        )


def seed_basic() -> World:
    """Khóa A1-1 (2 bài) + A2-3 + A2-4, vài từ + link mẫu."""
    w = World()
    w.course_a1_1 = w.course("A1-1")
    w.course_a2_3 = w.course("A2-3")
    w.course_a2_4 = w.course("A2-4")
    w.lesson_a1_l1 = w.lesson(w.course_a1_1, "L1 Katsudoo", 1, "Katsudoo")
    w.lesson_a1_l2 = w.lesson(w.course_a1_1, "L2 Rikai", 2, "Rikai")
    w.lesson_a2_3_l1 = w.lesson(w.course_a2_3, "L1 Katsudoo", 1, "Katsudoo")
    w.lesson_a2_4_l1 = w.lesson(w.course_a2_4, "L1 Katsudoo", 1, "Katsudoo")
    # あかるい: gốc ở A1-1/L1 (occurrence gốc CÓ dòng, §5.3(b)),
    # link ở A1-1/L2 và A2-3/L1.
    w.w_akarui = w.word(
        w.lesson_a1_l1, "あかるい", "あかるい", "sáng, tươi sáng"
    )
    w.occ_origin = w.occurrence(w.lesson_a1_l1, w.w_akarui)
    w.occ_l2 = w.occurrence(w.lesson_a1_l2, w.w_akarui)
    w.occ_a2_3 = w.occurrence(w.lesson_a2_3_l1, w.w_akarui)
    # 高い: gốc ở A1-1/L2, chỉ có occurrence gốc.
    w.w_takai = w.word(w.lesson_a1_l2, "高い", "たかい", "cao")
    w.occ_takai_origin = w.occurrence(w.lesson_a1_l2, w.w_takai)
    return w
