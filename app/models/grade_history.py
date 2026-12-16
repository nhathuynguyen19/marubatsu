"""Lịch sử chấm lưu hết (Chủ tịch quyết 15/12/2026).

grade_history append-only: mỗi lần chấm một dòng gọn, lưu tới khi
xóa tài khoản (không prune 90 ngày như audit chi tiết). Chỉ chủ
tài khoản xem lịch sử của mình. Xóa cứng từ/từ tự tạo thì FK về
NULL, snapshot written_form/reading giữ để hiển thị. Xóa tài
khoản cascade xóa lịch sử theo.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Boolean,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base

GRADE_HISTORY_SOURCES = ("study_card", "lookup_mini_modal", "sync")


class GradeHistory(Base):
    __tablename__ = "grade_history"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "client_event_id",
            name="uq_grade_history_user_event",
        ),
        CheckConstraint(
            "grade IN ('again', 'hard', 'good')",
            name="ck_grade_history_grade",
        ),
        CheckConstraint(
            "mastery_before IS NULL OR mastery_before IN "
            "('known', 'half', 'unknown', 'forgotten')",
            name="ck_grade_history_mastery_before",
        ),
        CheckConstraint(
            "mastery_after IN "
            "('known', 'half', 'unknown', 'forgotten')",
            name="ck_grade_history_mastery_after",
        ),
        CheckConstraint(
            "source IN ('study_card', 'lookup_mini_modal', 'sync')",
            name="ck_grade_history_source",
        ),
        # Đúng một đích lúc ghi; cả hai NULL chỉ sau xóa cứng đích
        # (FK SET NULL) — snapshot vẫn giữ.
        CheckConstraint(
            "NOT (word_id IS NOT NULL AND custom_word_id IS NOT NULL)",
            name="ck_grade_history_one_target",
        ),
        Index(
            "ix_grade_history_user_graded",
            "user_id", "graded_at",
        ),
        Index(
            "ix_grade_history_user_word_graded",
            "user_id", "word_id", "graded_at",
        ),
        Index(
            "ix_grade_history_user_custom_graded",
            "user_id", "custom_word_id", "graded_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    word_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("words.id", ondelete="SET NULL"),
        nullable=True,
    )
    custom_word_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("custom_words.id", ondelete="SET NULL"),
        nullable=True,
    )
    written_form_snapshot: Mapped[str] = mapped_column(
        String(50), nullable=False
    )
    reading_snapshot: Mapped[str] = mapped_column(
        String(50), nullable=False
    )
    grade: Mapped[str] = mapped_column(String(10), nullable=False)
    mastery_before: Mapped[str | None] = mapped_column(
        String(10), nullable=True
    )
    mastery_after: Mapped[str] = mapped_column(
        String(10), nullable=False
    )
    difficulty_before: Mapped[float | None] = mapped_column(
        Numeric(4, 2), nullable=True
    )
    difficulty_after: Mapped[float | None] = mapped_column(
        Numeric(4, 2), nullable=True
    )
    stability_before: Mapped[float | None] = mapped_column(
        Numeric(8, 2), nullable=True
    )
    stability_after: Mapped[float | None] = mapped_column(
        Numeric(8, 2), nullable=True
    )
    reps_before: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    reps_after: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    client_event_id: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    # Giờ chấm trên máy (sync offline có thể cũ); created_at là
    # mốc server ghi nhận, phân biệt sự kiện đến muộn.
    graded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    # Rollback lan moi nhat (16/12/2026): anchor = due_at khi cham
    # den han (last_marked_at hieu luc), snapshot before de khoi
    # phuc chinh xac; void append-only, khong xoa vat ly.
    anchor_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_marked_before: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ever_known_before: Mapped[bool | None] = mapped_column(
        Boolean, nullable=True
    )
    ranking_points: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    rolled_back_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    rollback_event_id: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(),
    )
