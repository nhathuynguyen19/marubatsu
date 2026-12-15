"""Chuông thông báo (V42, Chủ tịch code ngay 21:07 15/12/2026).

announcements: Manager chỉ soạn nháp, Admin duyệt đăng/đăng thẳng,
nháp deploy idempotent theo deploy_ref, ẩn/khôi phục giữ reads.
announcement_reads: PK (user, announcement), xóa tài khoản cascade.
"""

from __future__ import annotations

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, Index, Integer, String,
    Text, func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base

ANNOUNCEMENT_CATEGORIES = ("feature", "fix", "version")
ANNOUNCEMENT_STATUSES = ("draft", "published", "hidden", "discarded")
ANNOUNCEMENT_SOURCES = ("manual", "deploy")


class Announcement(Base):
    __tablename__ = "announcements"
    __table_args__ = (
        CheckConstraint(
            "category IN ('feature','fix','version')",
            name="ck_announcements_category"),
        CheckConstraint(
            "status IN ('draft','published','hidden','discarded')",
            name="ck_announcements_status"),
        CheckConstraint(
            "source IN ('manual','deploy')",
            name="ck_announcements_source"),
        Index("ix_announcements_status_published",
              "status", "published_at"),
        Index("ix_announcements_created", "created_at"),
        Index("uq_announcements_deploy_ref", "deploy_ref",
              unique=True,
              postgresql_where=sa.text("deploy_ref IS NOT NULL")),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
        server_default=sa.text("gen_random_uuid()"))
    category: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    summary: Mapped[str | None] = mapped_column(String(280))
    body: Mapped[str] = mapped_column(Text, nullable=False)
    version_label: Mapped[str | None] = mapped_column(String(60))
    cta_path: Mapped[str | None] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(
        String(20), nullable=False,
        server_default=sa.text("'draft'"), default="draft")
    source: Mapped[str] = mapped_column(
        String(20), nullable=False,
        server_default=sa.text("'manual'"), default="manual")
    deploy_ref: Mapped[str | None] = mapped_column(String(120))
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"))
    published_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"))
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True))
    hidden_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True))
    discarded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True))
    revision: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=sa.text("1"), default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now(), onupdate=func.now())


class AnnouncementRead(Base):
    __tablename__ = "announcement_reads"
    __table_args__ = (
        Index("ix_announcement_reads_announcement", "announcement_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    announcement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("announcements.id", ondelete="CASCADE"),
        primary_key=True)
    read_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False,
        server_default=func.now())
