"""Tất cả models Database v2 — import ở đây để Alembic gom đủ metadata.

17 bảng: users, courses, lessons, words, word_occurrences,
grammar_points, written_characters, kanji, grammar_foundations,
custom_words, refresh_tokens, learning_progress, user_study_state,
lesson_kanji, word_kanji, word_characters, foundation_grammar_points.
"""

from .base import Base
from .content import (
    Course,
    GrammarFoundation,
    GrammarPoint,
    Kanji,
    Lesson,
    Word,
    WordOccurrence,
    WrittenCharacter,
)
from .links import (
    FoundationGrammarPoint,
    LessonKanji,
    WordCharacter,
    WordKanji,
)
from .users import (
    CustomWord,
    LearningProgress,
    RefreshToken,
    User,
    UserStudyState,
)

__all__ = [
    "Base",
    "Course",
    "CustomWord",
    "FoundationGrammarPoint",
    "GrammarFoundation",
    "GrammarPoint",
    "Kanji",
    "LearningProgress",
    "Lesson",
    "LessonKanji",
    "RefreshToken",
    "User",
    "UserStudyState",
    "Word",
    "WordCharacter",
    "WordKanji",
    "WordOccurrence",
    "WrittenCharacter",
]
