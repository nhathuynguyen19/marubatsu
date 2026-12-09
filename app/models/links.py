"""Bảng nối (quan hệ n–n) — Database v2 §3.4.

Bảng: lesson_kanji, word_kanji, word_characters,
foundation_grammar_points.

Quy ước từ 02-database-v2.md + database-v2.dbml:
- Các bảng nối KHÔNG có is_deleted / is_activated — gỡ liên kết
  là xóa vật lý dòng, lập lại được từ dữ liệu gốc (suy ra).
- lesson_kanji / word_kanji: chỉ lập khi làm chức năng xem kanji.
- word_characters: cần cho chế độ viết — PK (word_id, character_id,
  position_in_word).
"""

import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class LessonKanji(Base):
    """Suy ra (tách chữ kanji khỏi từ trong bài) — chỉ lập khi làm kanji."""

    __tablename__ = "lesson_kanji"

    lesson_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lessons.id"), primary_key=True
    )
    kanji_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kanji.id"), primary_key=True
    )

    lesson: Mapped["Lesson"] = relationship("Lesson")
    kanji: Mapped["Kanji"] = relationship("Kanji")


class WordKanji(Base):
    """Suy ra (tách chữ kanji khỏi mặt chữ của từ) — chỉ lập khi làm kanji."""

    __tablename__ = "word_kanji"

    word_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("words.id"), primary_key=True
    )
    kanji_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("kanji.id"), primary_key=True
    )

    word: Mapped["Word"] = relationship("Word")
    kanji: Mapped["Kanji"] = relationship("Kanji")


class WordCharacter(Base):
    """Ký tự của từ — cần cho truy vấn 'từ này viết bằng những ký tự nào'."""

    __tablename__ = "word_characters"

    word_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("words.id"), primary_key=True
    )
    character_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("written_characters.id"),
        primary_key=True,
    )
    position_in_word: Mapped[int] = mapped_column(
        primary_key=True, nullable=False
    )

    word: Mapped["Word"] = relationship("Word", back_populates="character_links")
    character: Mapped["WrittenCharacter"] = relationship(
        "WrittenCharacter", back_populates="word_links"
    )


class FoundationGrammarPoint(Base):
    """TƯƠNG LAI — GrammarFoundation làm nền cho điểm ngữ pháp."""

    __tablename__ = "foundation_grammar_points"

    foundation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("grammar_foundations.id"),
        primary_key=True,
    )
    grammar_point_id: Mapped[str] = mapped_column(
        String(38), ForeignKey("grammar_points.id"), primary_key=True
    )

    foundation: Mapped["GrammarFoundation"] = relationship("GrammarFoundation")
    grammar_point: Mapped["GrammarPoint"] = relationship("GrammarPoint")
