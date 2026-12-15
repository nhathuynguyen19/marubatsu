"""Bản cài đặt Postgres cho mọi repository (SQLAlchemy 2.0 async)."""

from .common import PostgresEntityRepository
from .content import (
    PostgresCourseRepository,
    PostgresGrammarFoundationRepository,
    PostgresGrammarPointRepository,
    PostgresKanjiRepository,
    PostgresLessonRepository,
    PostgresWordOccurrenceRepository,
    PostgresWordRepository,
    PostgresWrittenCharacterRepository,
)
from .links import (
    PostgresFoundationGrammarPointRepository,
    PostgresLessonKanjiRepository,
    PostgresWordCharacterRepository,
    PostgresWordKanjiRepository,
)
from .users import (
    PostgresCustomWordRepository,
    PostgresFeedbackRepository,
    PostgresGradeHistoryRepository,
    PostgresLearningProgressRepository,
    PostgresRefreshTokenRepository,
    PostgresUserConsentRepository,
    PostgresUserRepository,
    PostgresUserStudyStateRepository,
)

__all__ = [
    "PostgresCourseRepository",
    "PostgresCustomWordRepository",
    "PostgresFeedbackRepository",
    "PostgresGradeHistoryRepository",
    "PostgresEntityRepository",
    "PostgresFoundationGrammarPointRepository",
    "PostgresGrammarFoundationRepository",
    "PostgresGrammarPointRepository",
    "PostgresKanjiRepository",
    "PostgresLearningProgressRepository",
    "PostgresLessonKanjiRepository",
    "PostgresLessonRepository",
    "PostgresRefreshTokenRepository",
    "PostgresUserConsentRepository",
    "PostgresUserRepository",
    "PostgresUserStudyStateRepository",
    "PostgresWordCharacterRepository",
    "PostgresWordKanjiRepository",
    "PostgresWordOccurrenceRepository",
    "PostgresWordRepository",
    "PostgresWrittenCharacterRepository",
]
