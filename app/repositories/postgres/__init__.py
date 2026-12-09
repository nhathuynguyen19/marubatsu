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
    PostgresLearningProgressRepository,
    PostgresUserRepository,
    PostgresUserStudyStateRepository,
    PostgresWordOverrideRepository,
)

__all__ = [
    "PostgresCourseRepository",
    "PostgresCustomWordRepository",
    "PostgresEntityRepository",
    "PostgresFoundationGrammarPointRepository",
    "PostgresGrammarFoundationRepository",
    "PostgresGrammarPointRepository",
    "PostgresKanjiRepository",
    "PostgresLearningProgressRepository",
    "PostgresLessonKanjiRepository",
    "PostgresLessonRepository",
    "PostgresUserRepository",
    "PostgresUserStudyStateRepository",
    "PostgresWordCharacterRepository",
    "PostgresWordKanjiRepository",
    "PostgresWordOccurrenceRepository",
    "PostgresWordOverrideRepository",
    "PostgresWordRepository",
    "PostgresWrittenCharacterRepository",
]
