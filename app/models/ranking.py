"""Ranking retention-first (Chủ tịch chốt 13/12/2026).

ranking_events: sổ điểm append-only, server tự ghi cùng transaction
với learning_progress khi chấm từ Kho. Sync/custom không sinh điểm.
ranking_league_members: league theo tuần (T2-CN Asia/Saigon).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base

LEAGUES = ("Đồng", "Bạc", "Vàng", "Bạch kim", "Kim cương")


class RankingEvent(Base):
    __tablename__ = "ranking_events"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_ranking_events_dedupe"),
        CheckConstraint("points >= 0", name="ck_ranking_events_points"),
        Index("ix_ranking_events_user_week", "user_id", "week_key"),
        Index("ix_ranking_events_user_month", "user_id", "month_key"),
        Index("ix_ranking_events_user_date", "user_id", "local_date"),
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
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    points: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    dedupe_key: Mapped[str] = mapped_column(String(200), nullable=False)
    local_date: Mapped[date] = mapped_column(Date, nullable=False)
    week_key: Mapped[str] = mapped_column(String(10), nullable=False)
    month_key: Mapped[str] = mapped_column(String(7), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class RankingLeagueMember(Base):
    __tablename__ = "ranking_league_members"
    __table_args__ = (
        CheckConstraint(
            "league BETWEEN 0 AND 4", name="ck_ranking_league_range"
        ),
        Index(
            "ix_ranking_league_week",
            "week_key",
            "league",
            "group_no",
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), primary_key=True
    )
    week_key: Mapped[str] = mapped_column(String(10), primary_key=True)
    league: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    group_no: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
