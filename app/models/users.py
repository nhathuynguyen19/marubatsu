"""Nhóm người dùng & học tập — Database v2 §3.2.

Bảng: users, custom_words, refresh_tokens, learning_progress,
user_study_state.

Quy ước từ 02-database-v2.md + database-v2.dbml:
- users: tài khoản trong app là chính, password_hash NOT NULL (BCrypt),
  KHÔNG có google_sub; role user/admin (Đ15 sửa đổi), CHECK (user, admin);
  refresh token KHÔNG lưu trên users mà ở bảng refresh_tokens riêng (Đ8).
- custom_words: model riêng, KHÔNG FK tới words.
- refresh_tokens: 1 dòng / máy-trình duyệt; chỉ lưu HASH (SHA-256 hex).
- learning_progress: FSRS đơn giản hóa — KHÔNG có ef/interval/due_at,
  chỉ stability + difficulty; CHECK đúng 1 trong 2 FK khác NULL.
- user_study_state: PK (user_id, scope_key); KHÔNG có current_idx.
- KHÔNG còn word_overrides (bỏ override hẳn, Đ24 09/12 ~10:35).
"""

from __future__ import annotations

import uuid
from datetime import datetime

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
    __table_args__ = (
        # V41: một role chính user/manager/admin (Chủ tịch chốt 15/12).
        CheckConstraint(
            "role IN ('user', 'manager', 'admin')",
            name="ck_users_role",
        ),
        # V14: username duy nhất, không chữ hoa (Chủ tịch chốt
        # 11/12 ~16:02 chốt cuối: regex a-z0-9_. dài 3–30, bắt đầu chữ/số;
        # API/FE kiểm trước, CHECK ở DB là chốt chặn cuối).
        Index(
            "uq_users_username_lower",
            sa.text("lower(username)"),
            unique=True,
        ),
        CheckConstraint(
            "username ~ '^[a-z0-9][a-z0-9._]{2,29}$'",
            name="ck_users_username_format",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    # V14: bắt buộc, hiện @<username> ở bảng xếp hạng; tài khoản cũ
    # được backfill từ email trong migration.
    username: Mapped[str] = mapped_column(String(30), nullable=False)
    # V21: thời điểm đổi username gần nhất, NULL chưa từng đổi.
    username_changed_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    password_hash: Mapped[str] = mapped_column(String(60), nullable=False)
    role: Mapped[str] = mapped_column(
        String(10),
        nullable=False,
        server_default=sa.text("'user'"),
        default="user",
    )
    # V41: optimistic locking chuyển role (hai Admin cùng thao tác).
    role_version: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=sa.text("1"), default=1
    )
    email_verified_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # V14: tên hiển thị không bắt buộc, cho phép NULL, đổi sau.
    name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    # V35: hiện công khai trên bảng xếp hạng. NULL = mặc định hiện
    # công khai (Chủ tịch chốt 14/12); chỉ False (người dùng tự tắt
    # trong Hồ sơ) mới ẩn khỏi bảng/league công khai.
    ranking_public: Mapped[bool | None] = mapped_column(
        Boolean, nullable=True
    )
    tour_seen: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.false(), default=False
    )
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
    # V18: lần đồng bộ cuối, ghi nền sau sync push throttle 60s.
    last_sync_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Refresh token KHÔNG lưu ở đây nữa (Đ8): xem bảng refresh_tokens.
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
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        "RefreshToken", back_populates="user"
    )
    consents: Mapped[list["UserConsent"]] = relationship(
        "UserConsent", back_populates="user"
    )
    progress_rows: Mapped[list["LearningProgress"]] = relationship(
        "LearningProgress", back_populates="user"
    )
    study_states: Mapped[list["UserStudyState"]] = relationship(
        "UserStudyState", back_populates="user"
    )
    feedbacks: Mapped[list["Feedback"]] = relationship(
        "Feedback", back_populates="user",
        foreign_keys="Feedback.user_id",
    )


class UserConsent(Base):
    """Bằng chứng đồng ý khi đăng ký — audit pháp lý (lỗi đỏ, 10/12).

    Một dòng / một lần đồng ý: ai (user_id), thời điểm (consented_at),
    mục đích (purpose), phiên bản chính sách (policy_version).
    User đồng ý lại khi chính sách đổi phiên bản thì thêm dòng mới —
    giữ lịch sử, không ghi đè. KHÔNG backfill cho user cũ: user đăng
    ký trước khi có cơ chế này thì không có bản ghi (không bịa bằng
    chứng); họ ở trạng thái "chưa có bằng chứng đồng ý".
    """

    __tablename__ = "user_consents"
    __table_args__ = (
        Index("ix_user_consents_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    purpose: Mapped[str] = mapped_column(String(200), nullable=False)
    policy_version: Mapped[str] = mapped_column(String(50), nullable=False)
    consented_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    user: Mapped["User"] = relationship("User", back_populates="consents")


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
    # (A) Đ16 điểm 5: link RIÊNG của user tới từ Kho — dòng custom được
    # giữ lại, đặt word_id trỏ từ Kho, KHÔNG chèn occurrence. NULL =
    # từ tự tạo thuần (không link). Admin link ở nhánh (b) vẫn chèn
    # occurrence (link chung) nên không dùng cột này.
    word_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("words.id"), nullable=True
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


class RefreshToken(Base):
    """Phiên đăng nhập — refresh token, 1 dòng / máy-trình duyệt (Đ8).

    Chỉ lưu HASH (SHA-256 hex) của refresh token, KHÔNG lưu token gốc.
    Xoay token chỉ đổi dòng của máy đó; đăng xuất 1 máy chỉ xóa dòng
    của máy đó; đăng xuất mọi máy = xóa hết dòng của user.

    Grace period (anh chốt 10/12 16:49, 60 giây): sau khi xoay, hash
    cũ giữ trong `previous_token_hash` tới `previous_token_expires_at`
    — request mang mã cũ trong khoảng đó được xoay tiếp thay vì 401,
    để 2 tab refresh cùng lúc không đá nhau ra ngoài.
    """

    __tablename__ = "refresh_tokens"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False
    )
    device_label: Mapped[str | None] = mapped_column(String(100), nullable=True)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # Hạn = lúc cấp + 7 ngày (refresh trượt — Đ7).
    expires_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    last_used_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Grace period (60 giây): hash của token vừa bị thay thế + lúc
    # hết grace. NULL khi phiên chưa xoay lần nào.
    previous_token_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    previous_token_expires_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # V23: thế hệ 2 và 3 trong ân hạn 5 phút.
    previous2_token_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    previous2_token_expires_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    previous3_token_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    previous3_token_expires_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    user: Mapped["User"] = relationship("User", back_populates="refresh_tokens")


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
    # V39: moc server ghi dong nay (push/grade), khac last_marked_at
    # (gio cham tren may). Pull hai may theo updated_at de grade
    # offline push cham khong bi watermark bo sot. NULL = dong cu
    # truoc V39 chua backfill o fake/test; pull fallback last_marked_at.
    updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, server_default=func.now()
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
        Index("ix_user_study_state_grammar_course_id", "grammar_course_id"),
        Index("ix_user_study_state_grammar_lesson_id", "grammar_lesson_id"),
    )

    # PK tổ hợp (user_id, scope_key) — KHÔNG có cột id riêng.
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), primary_key=True
    )
    scope_key: Mapped[str] = mapped_column(String(100), primary_key=True)
    # Từ đang học dở — id từ Kho HOẶC id từ tự tạo (deck §4.2 gồm cả
    # 2 loại). KHÔNG FK: một cột không FK được sang 2 bảng; FK cũ
    # sang words.id chặn lưu state khi đang học từ tự tạo (bỏ ở
    # migration V3, 10/12). Mất id trỏ tới cũng không lỗi: resume
    # §4.6 bắt đầu từ đầu deck khi không tìm thấy từ.
    current_word_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    # V15: khóa/bài đang học — cột thật để tải trước + đọc state
    # không phải soi checkpoint JSON (checkpoint vẫn giữ tương thích).
    # V36: FK ON DELETE SET NULL + index như V17 — xóa khóa/bài thì
    # vị trí resume trống, không chặn xóa, không mất tiến độ.
    current_course_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "courses.id",
            name="fk_user_study_state_current_course_id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )
    current_lesson_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "lessons.id",
            name="fk_user_study_state_current_lesson_id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )
    # V17: khóa/bài đang chọn ở tab Ngữ pháp để lần sau chỉ tải ngữ
    # pháp của khóa/bài đó (Chủ tịch giao 11/12 ~15:59); NULL =
    # chưa chọn = bộ lọc tất cả.
    grammar_course_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "courses.id",
            name="fk_user_study_state_grammar_course_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    grammar_lesson_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "lessons.id",
            name="fk_user_study_state_grammar_lesson_id",
            ondelete="SET NULL",
        ),
        nullable=True,
    )
    # V19: sidebar thu gọn theo tài khoản, mặc định mở.
    sidebar_is_collapsed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.false(), default=False
    )
    selected_lesson_ids: Mapped[list | None] = mapped_column(
        JSONB, nullable=True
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

    @property
    def guide_seen(self) -> bool | None:
        """Đã xem hướng dẫn Học — lưu trong checkpoint JSON (không cột
        riêng); property để schema Out đọc được guide_seen thật thay vì
        mặc định None. Client gửi guide_seen ở cấp trên của PUT state:
        service gộp vào checkpoint (lỗi 500 13/12 do schema có trường
        này mà service không nhận)."""
        if isinstance(self.checkpoint, dict) and "guide_seen" in self.checkpoint:
            return bool(self.checkpoint["guide_seen"])
        return None
