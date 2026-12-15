"""Protocol repository — hợp đồng tầng dữ liệu (Clean Architecture).

Service chỉ phụ thuộc vào các Protocol này, KHÔNG phụ thuộc bản
cài đặt Postgres (xem ``app.repositories.postgres``).
"""

from .common import CommonRepository, EntityRepository, EntityId, Include, T
from .content import (
    CourseRepository,
    GrammarFoundationRepository,
    GrammarPointRepository,
    KanjiRepository,
    LessonRepository,
    WordOccurrenceRepository,
    WordRepository,
    WrittenCharacterRepository,
)
from .links import (
    FoundationGrammarPointRepository,
    LessonKanjiRepository,
    WordCharacterRepository,
    WordKanjiRepository,
)
from .users import (
    CustomWordRepository,
    FeedbackRepository,
    GradeHistoryRepository,
    LearningProgressRepository,
    RefreshTokenRepository,
    UserConsentRepository,
    UserRepository,
    UserStudyStateRepository,
)

__all__ = [
    "CommonRepository",
    "CourseRepository",
    "CustomWordRepository",
    "FeedbackRepository",
    "GradeHistoryRepository",
    "EntityId",
    "EntityRepository",
    "FoundationGrammarPointRepository",
    "GrammarFoundationRepository",
    "GrammarPointRepository",
    "Include",
    "KanjiRepository",
    "LearningProgressRepository",
    "LessonKanjiRepository",
    "LessonRepository",
    "RefreshTokenRepository",
    "T",
    "UserConsentRepository",
    "UserRepository",
    "UserStudyStateRepository",
    "WordCharacterRepository",
    "WordKanjiRepository",
    "WordOccurrenceRepository",
    "WordRepository",
    "WrittenCharacterRepository",
]
