"""Phản hồi của user gửi cho admin — bảng feedbacks (thêm ở migration V4).

Anh giao 10/12 ~12:20 (qua thư ký): bảng feedbacks (bảng thứ 18,
sau 17 bảng Database v2) + API feedback (gửi feedback, xem danh sách
cho admin). Bảng này làm trước để Code Business làm API trên nền V4.

Thiết kế (giám đốc giao):
- id UUID PK; mặc định DB là gen_random_uuid() (Postgres 16, core);
  phía Python vẫn default=uuid.uuid4 như mọi bảng khác để id có ngay
  khi tạo entity, trước cả flush.
- user_id NULL được, FK users.id ON DELETE SET NULL — feedback còn
  lại khi tài khoản bị xóa vật lý (không cascade xóa feedback).
- type: bug / suggestion / question / other (CHECK).
- content TEXT, giới hạn tối đa 5000 ký tự ở tầng API.
- page VARCHAR(255) NULL (V20, Chủ tịch giao 11/12 ~16:10 làm thật
  tính năng góp ý): trang user đang ở khi gửi góp ý; NULL = góp ý
  cũ/không rõ trang. Đủ bộ người gửi (user_id) / thời gian
  (created_at) / nội dung (content) / trang (page) / trạng thái
  (status) cho danh sách quản trị.
- status: new / in_progress / resolved / closed (CHECK), mặc định new.
- admin_reply TEXT NULL — trống lúc mới gửi.
- created_at / updated_at TIMESTAMPTZ, mặc định now(); updated_at tự
  đổi khi admin đổi trạng thái/trả lời (onupdate).
- Index: user_id, status, created_at DESC (danh sách admin mới nhất
  trước).
- KHÔNG có cờ is_deleted/is_activated: xóa feedback là xóa vật lý
  (theo §3.7 — bảng không cờ thì delete xóa dòng).
"""

import uuid

import sqlalchemy as sa
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base


class Feedback(Base):
    """Một phản hồi user gửi cho admin."""

    __tablename__ = "feedbacks"
    __table_args__ = (
        CheckConstraint(
            "type IN ('bug', 'suggestion', 'question', 'other')",
            name="ck_feedbacks_type",
        ),
        CheckConstraint(
            "status IN ('new', 'in_progress', 'resolved', 'closed')",
            name="ck_feedbacks_status",
        ),
        Index("ix_feedbacks_user_id", "user_id"),
        Index("ix_feedbacks_status", "status"),
        Index("ix_feedbacks_page", "page"),
        CheckConstraint(
            "reply_visibility IS NULL OR reply_visibility IN "
            "('internal', 'sender')",
            name="ck_feedbacks_reply_visibility",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=sa.text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    # V20: trang user đang ở khi gửi góp ý (vd /study, /grammar) —
    # Chủ tịch giao làm thật tính năng góp ý 11/12 ~16:10; NULL =
    # góp ý cũ/không rõ trang.
    page: Mapped[str | None] = mapped_column(String(255), nullable=True)
    context_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    context_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=sa.text("'new'"),
        default="new",
    )
    admin_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    # V41 Manager: ai trả lời, hiện cho người gửi hay chỉ nội bộ
    # (khách anonymous không có tài khoản nên chỉ lưu nội bộ),
    # mốc sửa/thu hồi trả lời. NULL = trả lời cũ trước V41.
    reply_author_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )
    reply_visibility: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )
    reply_updated_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    reply_withdrawn_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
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

    user: Mapped["User | None"] = relationship(
        "User", back_populates="feedbacks", foreign_keys=[user_id]
    )


# Index created_at DESC — danh sách admin (mới nhất trước).
Index("ix_feedbacks_created_at_desc", Feedback.created_at.desc())
