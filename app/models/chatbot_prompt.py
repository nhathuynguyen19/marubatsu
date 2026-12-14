"""Phiên bản system prompt chatbot do Admin sửa (V38).

Mỗi lần lưu nháp là một dòng bất biến; kích hoạt chỉ đổi trạng thái
active/archived trong một transaction nên rollback là kích hoạt lại
dòng cũ, không sửa/xóa lịch sử. Đúng một dòng active nhờ partial
unique index ở migration. created_by/activated_by FK users SET NULL
để lịch sử còn khi tài khoản admin bị xóa.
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
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class ChatbotPromptVersion(Base):
    __tablename__ = "chatbot_prompt_versions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'active', 'archived')",
            name="ck_chatbot_prompt_status",
        ),
        CheckConstraint(
            "char_length(btrim(prompt_content)) BETWEEN 20 AND 20000",
            name="ck_chatbot_prompt_length",
        ),
        Index(
            "uq_chatbot_prompt_one_active",
            "status",
            unique=True,
            postgresql_where=sa.text("status = 'active'"),
        ),
        Index("ix_chatbot_prompt_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
        server_default=sa.text("gen_random_uuid()"),
    )
    version_no: Mapped[int] = mapped_column(
        Integer, nullable=False, unique=True
    )
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    # Tên cột chứa "prompt" để trigger db_audit (V38) che giá trị.
    prompt_content: Mapped[str] = mapped_column(Text, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="draft",
        server_default=sa.text("'draft'"),
    )
    is_default: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False,
        server_default=sa.text("false"),
    )
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    activated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    activated_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
