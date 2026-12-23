"""Tất cả models Database v2 — import ở đây để Alembic gom đủ metadata.

19 bảng: users, courses, lessons, words, word_occurrences,
grammar_points, written_characters, kanji, grammar_foundations,
custom_words, refresh_tokens, learning_progress, user_study_state,
lesson_kanji, word_kanji, word_characters, foundation_grammar_points,
feedbacks (thêm ở V4, 10/12), user_consents.
"""

from .base import Base
from .content import (
    Course,
    GrammarExample,
    GrammarFoundation,
    GrammarPoint,
    GrammarPointRelation,
    GrammarPointTag,
    GrammarSource,
    GrammarTag,
    Kanji,
    Lesson,
    Word,
    WordOccurrence,
    WrittenCharacter,
)
from .abuse import AbuseAlert
from .announcement import Announcement, AnnouncementRead
from .chatbot_prompt import ChatbotPromptVersion
from .admin_audit import AdminAuditLog
from .db_audit import DbAuditLog
from .feedback import Feedback
from .grade_history import GradeHistory
from .manager import (
    ContentDraft,
    ContentDraftItem,
    ManagementSession,
    ManagerNotification,
    TotpRecoveryCode,
    TrustedDevice,
    UserTotpCredential,
)
from .ranking import RankingEvent, RankingLeagueMember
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
    UserConsent,
    UserStudyState,
)

__all__ = [
    "AbuseAlert",
    "Announcement",
    "AnnouncementRead",
    "AdminAuditLog",
    "DbAuditLog",
    "Base",
    "ChatbotPromptVersion",
    "ContentDraft",
    "ContentDraftItem",
    "ManagementSession",
    "ManagerNotification",
    "TotpRecoveryCode",
    "TrustedDevice",
    "UserTotpCredential",
    "Course",
    "CustomWord",
    "Feedback",
    "FoundationGrammarPoint",
    "GrammarExample",
    "GrammarFoundation",
    "GrammarPoint",
    "GrammarPointRelation",
    "GrammarPointTag",
    "GrammarSource",
    "GrammarTag",
    "GradeHistory",
    "Kanji",
    "LearningProgress",
    "Lesson",
    "LessonKanji",
    "RankingEvent",
    "RankingLeagueMember",
    "RefreshToken",
    "User",
    "UserConsent",
    "UserStudyState",
    "Word",
    "WordCharacter",
    "WordKanji",
    "WordOccurrence",
    "WrittenCharacter",
]
