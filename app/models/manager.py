"""Bảng role Manager (V41, Chủ tịch duyệt mock 15/12/2026).

Nháp nội dung + mục nháp, TOTP/recovery, phiên quản lý, máy tin
cậy và thông báo nội bộ. Secret TOTP chỉ lưu bản mã hóa; token
phiên/máy tin cậy và recovery code chỉ lưu hash SHA-256.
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
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .base import Base

DRAFT_ITEM_STATUSES = (
    "draft", "pending_review", "changes_requested",
    "approved_applied", "rejected", "cancelled", "expired",
    "conflict",
)


class ContentDraft(Base):
    __tablename__ = "content_drafts"
    __table_args__ = (
        Index("ix_content_drafts_owner_created", "owner_id", "created_at"),
        Index("ix_content_drafts_created", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
        server_default=sa.text("gen_random_uuid()"),
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )
    submitted_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    owner: Mapped["User"] = relationship("User")
    items: Mapped[list["ContentDraftItem"]] = relationship(
        "ContentDraftItem", back_populates="draft",
        cascade="all, delete-orphan",
        order_by="ContentDraftItem.position",
    )


class ContentDraftItem(Base):
    __tablename__ = "content_draft_items"
    __table_args__ = (
        CheckConstraint(
            "content_type IN ('vocabulary','grammar','foundation','kanji')",
            name="ck_draft_items_content_type",
        ),
        CheckConstraint(
            "operation IN ('create','update','soft_delete','restore')",
            name="ck_draft_items_operation",
        ),
        CheckConstraint(
            "status IN ('draft','pending_review','changes_requested',"
            "'approved_applied','rejected','cancelled','expired',"
            "'conflict')",
            name="ck_draft_items_status",
        ),
        Index("ix_draft_items_draft_status", "draft_id", "status"),
        Index(
            "ix_draft_items_target",
            "content_type", "target_id", "status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
        server_default=sa.text("gen_random_uuid()"),
    )
    draft_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("content_drafts.id", ondelete="CASCADE"),
        nullable=False,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String(20), nullable=False)
    operation: Mapped[str] = mapped_column(String(20), nullable=False)
    # Id đích dạng chuỗi: từ/kiến thức nền/Kanji là UUID, ngữ pháp
    # là g-uuid String(38); create thì NULL.
    target_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    payload: Mapped[dict] = mapped_column(
        JSONB, nullable=False,
        server_default=sa.text("'{}'::jsonb"), default=dict,
    )
    status: Mapped[str] = mapped_column(
        String(30), nullable=False,
        server_default=sa.text("'draft'"), default="draft",
    )
    base_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    base_snapshot: Mapped[dict | None] = mapped_column(
        JSONB, nullable=True
    )
    depends_on_item_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("content_draft_items.id", ondelete="SET NULL"),
        nullable=True,
    )
    review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True,
    )
    reviewed_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    applied_target_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    version: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=sa.text("1"), default=1
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )

    draft: Mapped[ContentDraft] = relationship(
        ContentDraft, back_populates="items"
    )


class UserTotpCredential(Base):
    __tablename__ = "user_totp_credentials"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True,
    )
    # Bản mã hóa secret (không bao giờ bản rõ); pending_* là secret
    # chờ xác nhận mã đầu tiên, hết hạn ngắn.
    secret_ciphertext: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    pending_ciphertext: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    pending_expires_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    enabled_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_used_step: Mapped[int | None] = mapped_column(
        sa.BigInteger, nullable=True
    )
    failed_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=sa.text("0"), default=0
    )
    locked_until: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now(),
    )


class TotpRecoveryCode(Base):
    __tablename__ = "totp_recovery_codes"
    __table_args__ = (
        Index("ix_totp_recovery_user", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
        server_default=sa.text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    code_hash: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False
    )
    used_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class ManagementSession(Base):
    __tablename__ = "management_sessions"
    __table_args__ = (
        Index("ix_mgmt_sessions_user", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
        server_default=sa.text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False
    )
    role_snapshot: Mapped[str] = mapped_column(String(10), nullable=False)
    # Mốc step-up TOTP thật gần nhất; phiên mở bằng máy tin cậy
    # không cập nhật mốc này nên thao tác nhạy cảm vẫn hỏi mã.
    last_step_up_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    via_trusted_device: Mapped[bool] = mapped_column(
        Boolean, nullable=False,
        server_default=sa.false(), default=False,
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_activity_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    absolute_expires_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revoked_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class TrustedDevice(Base):
    __tablename__ = "trusted_devices"
    __table_args__ = (
        Index("ix_trusted_devices_user", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
        server_default=sa.text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False
    )
    # Hash token ngay trước lần xoay gần nhất: dùng lại sau cửa sổ
    # chuyển đổi ngắn = dấu hiệu sao chép cookie.
    previous_token_hash: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    previous_valid_until: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    device_label: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    role_at_grant: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_used_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoke_reason: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )


class ManagerNotification(Base):
    __tablename__ = "manager_notifications"
    __table_args__ = (
        Index(
            "ix_manager_notifications_user_created",
            "user_id", "created_at",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
        server_default=sa.text("gen_random_uuid()"),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    kind: Mapped[str] = mapped_column(String(60), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_type: Mapped[str | None] = mapped_column(
        String(50), nullable=True
    )
    target_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True
    )
    read_at: Mapped[DateTime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
