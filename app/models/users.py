"""Nhóm người dùng & học tập — Database v2 §3.2.

Bảng: users, custom_words, word_overrides, learning_progress,
user_study_state.

Quy ước từ 02-database-v2.md + database-v2.dbml:
- users: tài khoản trong app là chính, password_hash NOT NULL (BCrypt),
  KHÔNG có google_sub; refresh/reset token chỉ lưu hash + hạn.
- custom_words: model riêng, KHÔNG FK tới words.
- word_overrides: chỉ có is_activated (mặc định True), KHÔNG có is_deleted.
- learning_progress: FSRS đơn giản hóa — KHÔNG có ef/interval/due_at,
  chỉ stability + difficulty; CHECK đúng 1 trong 2 FK khác NULL.
- user_study_state: PK (user_id, scope_key); KHÔNG có current_idx.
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
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(60), nullable=False)
    email_verified_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    last_login_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    refresh_token_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True
    )
    refresh_token_expired_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reset_password_token_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    reset_password_token_expired_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.false(), default=False
    )
    is_activated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.true(), default=True
    )

    custom_words: Mapped[list["CustomWord"]] = relationship(
        "CustomWord", back_populates="user"
    )
    word_overrides: Mapped[list["WordOverride"]] = relationship(
        "WordOverride", back_populates="user"
    )
    progress_rows: Mapped[list["LearningProgress"]] = relationship(
        "LearningProgress", back_populates="user"
    )
    study_states: Mapped[list["UserStudyState"]] = relationship(
        "UserStudyState", back_populates="user"
    )


class CustomWord(Base):
    """Từ tự tạo của mỗi user — model riêng, KHÔNG kế thừa Word."""

    __tablename__ = "custom_words"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "written_form", "reading",
            name="uq_custom_words_user_pair",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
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

    user: Mapped["User"] = relationship("User", back_populates="custom_words")
    lesson: Mapped["Lesson"] = relationship(
        "Lesson", back_populates="custom_words"
    )
    progress_rows: Mapped[list["LearningProgress"]] = relationship(
        "LearningProgress", back_populates="custom_word"
    )


class WordOverride(Base):
    """Bản sửa của user trên từ Kho — tối đa 1 bản / user / từ."""

    __tablename__ = "word_overrides"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "word_id", name="uq_word_overrides_user_word"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    word_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("words.id"), nullable=False
    )
    word: Mapped[str] = mapped_column(String(50), nullable=False)
    reading: Mapped[str] = mapped_column(String(50), nullable=False)
    meaning: Mapped[str | None] = mapped_column(String(200), nullable=True)
    edited_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    # Chỉ có is_activated, KHÔNG có is_deleted (02-database-v2.md §3.7).
    # Reset đặt false, KHÔNG xóa dòng; sửa lại dùng lại dòng đó, bật true.
    is_activated: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.true(), default=True
    )

    user: Mapped["User"] = relationship("User", back_populates="word_overrides")
    word_obj: Mapped["Word"] = relationship("Word", back_populates="overrides")


class LearningProgress(Base):
    """Tiến độ ôn theo FSRS đơn giản hóa.

    KHÔNG lưu ef, review_interval, due_at, % nhớ — interval/due suy ra
    từ stability + mức nhớ mục tiêu 90% (Phần 3 định công thức).
    """

    __tablename__ = "learning_progress"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "word_id", name="uq_learning_progress_user_word"
        ),
        UniqueConstraint(
            "user_id",
            "custom_word_id",
            name="uq_learning_progress_user_custom_word",
        ),
        # Đ2: forgotten là giá trị riêng; unknown chỉ dành cho từ chưa từng thuộc.
        CheckConstraint(
            "mastery_level IN ('known', 'half', 'unknown', 'forgotten')",
            name="ck_learning_progress_mastery_level",
        ),
        # B1: đúng một trong hai FK khác NULL.
        CheckConstraint(
            "(word_id IS NOT NULL) <> (custom_word_id IS NOT NULL)",
            name="ck_learning_progress_one_target",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    word_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("words.id"), nullable=True
    )
    custom_word_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("custom_words.id"), nullable=True
    )
    mastery_level: Mapped[str] = mapped_column(String(10), nullable=False)
    last_marked_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    reps: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=sa.text("0"), default=0
    )
    difficulty: Mapped[float | None] = mapped_column(
        Numeric(4, 2), nullable=True
    )
    stability: Mapped[float | None] = mapped_column(
        Numeric(8, 2), nullable=True
    )
    ever_known: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.false(), default=False
    )

    user: Mapped["User"] = relationship("User", back_populates="progress_rows")
    word: Mapped["Word | None"] = relationship(
        "Word", back_populates="progress_rows"
    )
    custom_word: Mapped["CustomWord | None"] = relationship(
        "CustomWord", back_populates="progress_rows"
    )


class UserStudyState(Base):
    """Vị trí đang học + tùy chọn, đồng bộ theo tài khoản."""

    __tablename__ = "user_study_state"
    __table_args__ = (
        CheckConstraint(
            "write_mode IS NULL OR write_mode IN ('guide', 'free')",
            name="ck_user_study_state_write_mode",
        ),
        Index("ix_user_study_state_user_scope", "user_id", "scope_key"),
    )

    # PK tổ hợp (user_id, scope_key) — KHÔNG có cột id riêng.
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), primary_key=True
    )
    scope_key: Mapped[str] = mapped_column(String(100), primary_key=True)
    current_word_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("words.id"), nullable=True
    )
    checkpoint: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    write_mode: Mapped[str | None] = mapped_column(String(10), nullable=True)
    sound_on: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    sound_volume: Mapped[float | None] = mapped_column(
        Numeric(3, 2), nullable=True
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    user: Mapped["User"] = relationship("User", back_populates="study_states")
    current_word: Mapped["Word | None"] = relationship("Word")
