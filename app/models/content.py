"""Nhóm nội dung dùng chung — Database v2 §3.1.

Bảng: courses, lessons, words, word_occurrences, grammar_points,
written_characters, kanji, grammar_foundations.

Quy ước từ 02-database-v2.md + database-v2.dbml:
- Chỉ đọc với user, chỉ pipeline (cào Minato) ghi.
- words: meaning NULL được; KHÔNG có source/legacy_id/pos_id.
- word_occurrences: KHÔNG có cột position (đã bỏ 13:53).
- grammar_points: id VARCHAR PK dạng g-uuid (không phải UUID).
- kanji, grammar_foundations: bảng tương lai, chưa có dữ liệu.
- JSON: examples (grammar_points), stroke_data (written_characters) → JSONB.
"""

import uuid

import sqlalchemy as sa
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class Course(Base):
    __tablename__ = "courses"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    code: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)
    course_id: Mapped[str | None] = mapped_column(String(30), nullable=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.false(), default=False
    )
    is_activated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.true(), default=True
    )
    # Cache-delta V5: mốc thay đổi của khóa — chỉ đổi khi seed lại /
    # migration, vì courses không có API sửa (xem catalog_versions).
    edited_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Q2 cache server (V10): ai tạo dòng Kho + dòng có công khai không.
    # Chỉ dòng admin tạo + công khai mới là dữ liệu chung; dòng nháp /
    # riêng (is_public=false) không vào catalog công khai.
    creator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.true(), default=True
    )

    lessons: Mapped[list["Lesson"]] = relationship(
        "Lesson", back_populates="course"
    )


class Lesson(Base):
    __tablename__ = "lessons"
    __table_args__ = (
        UniqueConstraint(
            "course_id", "name", name="uq_lessons_course_name"
        ),
        CheckConstraint(
            "book_type IN ('Katsudoo', 'Rikai')",
            name="ck_lessons_book_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("courses.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    lesson_number: Mapped[int] = mapped_column(Integer, nullable=False)
    book_type: Mapped[str] = mapped_column(String(10), nullable=False)
    url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.false(), default=False
    )
    is_activated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.true(), default=True
    )
    # Cache-delta V5: mốc thay đổi của bài — chỉ đổi khi seed lại /
    # migration, vì lessons không có API sửa (xem catalog_versions).
    edited_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Q2 cache server (V10): xem Course.
    creator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.true(), default=True
    )

    course: Mapped["Course"] = relationship("Course", back_populates="lessons")
    words: Mapped[list["Word"]] = relationship(
        "Word", back_populates="first_lesson"
    )
    occurrences: Mapped[list["WordOccurrence"]] = relationship(
        "WordOccurrence", back_populates="lesson"
    )
    grammar_points: Mapped[list["GrammarPoint"]] = relationship(
        "GrammarPoint", back_populates="lesson"
    )
    custom_words: Mapped[list["CustomWord"]] = relationship(
        "CustomWord", back_populates="lesson"
    )


class Word(Base):
    """Từ chính — lưu 1 lần ở lần xuất hiện đầu tiên."""

    __tablename__ = "words"
    __table_args__ = (
        UniqueConstraint(
            "written_form", "reading", name="uq_words_written_reading"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lessons.id"), nullable=False
    )
    written_form: Mapped[str] = mapped_column(String(50), nullable=False)
    reading: Mapped[str] = mapped_column(String(50), nullable=False)
    meaning: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    edited_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.false(), default=False
    )
    is_activated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.true(), default=True
    )
    # Q2 cache server (V10): xem Course.
    creator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.true(), default=True
    )

    first_lesson: Mapped["Lesson"] = relationship(
        "Lesson", back_populates="words"
    )
    # Các dòng con do từ sở hữu (occurrences / tiến độ / ký tự):
    # xóa hẳn từ phải xóa luôn chúng — KHÔNG có cascade, SQLAlchemy
    # sẽ thử blank FK `word_id` của dòng con (là PK của
    # word_characters) khi xóa từ → AssertionError 500 (đã tái hiện:
    # DELETE /kho/words lỗi khi từ có word_characters links).
    occurrences: Mapped[list["WordOccurrence"]] = relationship(
        "WordOccurrence",
        back_populates="word",
        cascade="all, delete-orphan",
    )
    progress_rows: Mapped[list["LearningProgress"]] = relationship(
        "LearningProgress",
        back_populates="word",
        cascade="all, delete-orphan",
    )
    character_links: Mapped[list["WordCharacter"]] = relationship(
        "WordCharacter",
        back_populates="word",
        cascade="all, delete-orphan",
    )


class WordOccurrence(Base):
    """Lần xuất hiện (từ liên kết). KHÔNG có cột position."""

    __tablename__ = "word_occurrences"
    __table_args__ = (
        UniqueConstraint(
            "lesson_id", "word_id", name="uq_word_occurrences_lesson_word"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lessons.id"), nullable=False
    )
    word_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("words.id"), nullable=False
    )
    # Cache-delta V5: mốc thay đổi của lần xuất hiện — seed / thêm
    # occurrence mới đóng dấu now(); xóa vật lý occurrence thì bump
    # edited_at của từ chủ (dòng bị xóa không để lại tombstone).
    edited_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Q2 cache server (V10): xem Course. Occurrence của từ nháp cũng
    # là nháp — catalog công khai lọc theo cột này.
    creator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.true(), default=True
    )

    lesson: Mapped["Lesson"] = relationship(
        "Lesson", back_populates="occurrences"
    )
    word: Mapped["Word"] = relationship("Word", back_populates="occurrences")


class GrammarPoint(Base):
    __tablename__ = "grammar_points"
    __table_args__ = (
        Index("ix_grammar_points_course_id", "course_id"),
    )

    # Giữ nguyên id live dạng g-uuid, vd g-1bffb4c5-... — KHÔNG phải UUID.
    id: Mapped[str] = mapped_column(String(38), primary_key=True)
    lesson_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("lessons.id"), nullable=False
    )
    # V16: khóa của điểm ngữ pháp để lọc/tìm theo khóa trực tiếp
    # (Chủ tịch giao 11/12 ~15:53); backfill từ lessons.course_id.
    course_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("courses.id", name="fk_grammar_points_course_id"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    pattern: Mapped[str] = mapped_column(String(500), nullable=False)
    usage: Mapped[str] = mapped_column(Text, nullable=False)
    examples: Mapped[dict | list] = mapped_column(JSONB, nullable=False)
    # V27 (Chủ tịch chốt 11/12 ~21:14): thẻ hiện mẫu/nghĩa/công thức,
    # ví dụ + nhãn + thể liên quan + nguồn tách bảng riêng bên dưới.
    meaning: Mapped[str | None] = mapped_column(String(255), nullable=True)
    formula: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=sa.text("0"), default=0
    )
    source_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("grammar_sources.id", name="fk_grammar_points_source_id"),
        nullable=True,
    )
    url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    canonical_point_id: Mapped[str | None] = mapped_column(
        String(38), ForeignKey("grammar_points.id"), nullable=True
    )
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.false(), default=False
    )
    is_activated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.true(), default=True
    )
    # Cache-delta V5: mốc thay đổi của điểm ngữ pháp — admin tạo /
    # sửa / xóa mềm đều đóng dấu (xem CatalogService).
    edited_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Q2 cache server (V10): xem Course.
    creator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.true(), default=True
    )

    lesson: Mapped["Lesson"] = relationship(
        "Lesson", back_populates="grammar_points"
    )
    canonical_point: Mapped["GrammarPoint | None"] = relationship(
        "GrammarPoint", remote_side="GrammarPoint.id"
    )


class GrammarSource(Base):
    """V27: nguồn dữ liệu ngữ pháp (vd Marugoto Online, Minato)."""

    __tablename__ = "grammar_sources"
    __table_args__ = (UniqueConstraint("name", name="uq_grammar_sources_name"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
        server_default=sa.text("gen_random_uuid()"),
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    url: Mapped[str | None] = mapped_column(String(2048), nullable=True)


class GrammarExample(Base):
    """V27: ví dụ tách bảng riêng, backfill từ examples JSONB."""

    __tablename__ = "grammar_examples"
    __table_args__ = (
        Index("ix_grammar_examples_point_sort", "grammar_point_id", "sort_order"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
        server_default=sa.text("gen_random_uuid()"),
    )
    grammar_point_id: Mapped[str] = mapped_column(
        String(38),
        ForeignKey("grammar_points.id", name="fk_grammar_examples_point",
                   ondelete="CASCADE"),
        nullable=False,
    )
    japanese: Mapped[str] = mapped_column(Text, nullable=False)
    reading: Mapped[str | None] = mapped_column(Text, nullable=True)
    meaning: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=sa.text("0"), default=0
    )
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.false(), default=False
    )
    edited_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class GrammarTag(Base):
    """V27: nhãn lọc ngữ pháp, bấm được; một điểm nhiều nhãn."""

    __tablename__ = "grammar_tags"
    __table_args__ = (UniqueConstraint("name", name="uq_grammar_tags_name"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
        server_default=sa.text("gen_random_uuid()"),
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    sort_order: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=sa.text("0"), default=0
    )


class GrammarPointTag(Base):
    __tablename__ = "grammar_point_tags"
    __table_args__ = (Index("ix_grammar_point_tags_tag", "tag_id"),)

    grammar_point_id: Mapped[str] = mapped_column(
        String(38),
        ForeignKey("grammar_points.id", name="fk_grammar_point_tags_point",
                   ondelete="CASCADE"),
        primary_key=True,
    )
    tag_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("grammar_tags.id", name="fk_grammar_point_tags_tag",
                   ondelete="CASCADE"),
        primary_key=True,
    )


class GrammarPointRelation(Base):
    """V27: thể/điểm ngữ pháp liên quan."""

    __tablename__ = "grammar_point_relations"
    __table_args__ = (
        CheckConstraint(
            "grammar_point_id <> related_grammar_point_id",
            name="ck_grammar_relations_not_self",
        ),
    )

    grammar_point_id: Mapped[str] = mapped_column(
        String(38),
        ForeignKey("grammar_points.id", name="fk_grammar_relations_point",
                   ondelete="CASCADE"),
        primary_key=True,
    )
    related_grammar_point_id: Mapped[str] = mapped_column(
        String(38),
        ForeignKey("grammar_points.id", name="fk_grammar_relations_related",
                   ondelete="CASCADE"),
        primary_key=True,
    )
    relation: Mapped[str | None] = mapped_column(String(50), nullable=True)


class WrittenCharacter(Base):
    """Ký tự viết — 982 ký tự = 837 kanji / 70 hiragana / 75 katakana."""

    __tablename__ = "written_characters"
    __table_args__ = (
        CheckConstraint(
            "character_type IN ('kanji', 'hiragana', 'katakana')",
            name="ck_written_characters_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    character: Mapped[str] = mapped_column(
        String(10), unique=True, nullable=False
    )
    character_type: Mapped[str] = mapped_column(String(10), nullable=False)
    stroke_data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    # Chỉ có is_deleted, KHÔNG có is_activated (§3.7).
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.false(), default=False
    )
    # V12 cache server (khuyến nghị (ii), anh chọn 11/12 07:07): mốc
    # thay đổi của ký tự viết — tính version bằng timestamp-max như
    # các nhóm khác.
    edited_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Q2 cache server (V10): xem Course.
    creator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.true(), default=True
    )

    word_links: Mapped[list["WordCharacter"]] = relationship(
        "WordCharacter", back_populates="character"
    )


class Kanji(Base):
    """Kanji trong Kho: on/kun, nghĩa Việt, Hán-Việt, dữ liệu nét."""

    __tablename__ = "kanji"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    character: Mapped[str] = mapped_column(
        String(10), unique=True, nullable=False
    )
    # V22: dữ liệu nét {p: [...], m: [...]} để vẽ/viết ở tab Kanji
    # (Chủ tịch báo thiếu nét 11/12 ~16:00); seed/backfill từ
    # written_characters.stroke_data theo character.
    stroke_data: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    on_reading: Mapped[str | None] = mapped_column(String(100), nullable=True)
    kun_reading: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    meaning: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Hán-Việt — seed kanji (anh duyệt 10/12 23:22). NULL vì nguồn
    # Hán-Việt hiện chỉ có 14 chữ mẫu (KANJI_SAMPLE ở tab Kanji);
    # 823 chữ còn lại để NULL, không bịa (xem scripts/seed_kanji.py).
    han_viet: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # Chỉ có is_deleted, KHÔNG có is_activated (§3.7).
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.false(), default=False
    )
    # Q8 cache server (V11): mốc thay đổi của chữ kanji — tính
    # version bằng timestamp-max như các nhóm khác.
    edited_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Q2 cache server (V10): xem Course.
    creator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.true(), default=True
    )


class GrammarFoundation(Base):
    """Bảng tương lai — kiến thức nền tảng (nhóm động từ, thể từ điển...)."""

    __tablename__ = "grammar_foundations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    topic: Mapped[str] = mapped_column(String(100), nullable=False)
    group_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    example: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Chỉ có is_deleted, KHÔNG có is_activated (§3.7).
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.false(), default=False
    )
    # Q8 cache server (V11): mốc thay đổi của kiến thức nền — tính
    # version bằng timestamp-max như các nhóm khác.
    edited_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Q2 cache server (V10): xem Course.
    creator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.true(), default=True
    )
