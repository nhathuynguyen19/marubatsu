"""Cảnh báo tải dữ liệu bất thường — bảng abuse_alerts (V34).

Truy vết chống crawl theo chốt 13/12/2026: chỉ điều khoản + truy vết,
không DRM/mã hóa cache. Riêng tư tối thiểu: không lưu IP thô, chỉ
ip_hash (HMAC) + dải mạng đã che + User-Agent rút gọn + thống kê
đường dẫn. Tự xóa sau 90 ngày (prune khi ghi cảnh báo mới).
Admin xem qua GET /admin/abuse-alerts, đánh dấu đã xem bằng
POST /admin/abuse-alerts/{id}/review. Không có endpoint sửa nội dung.
"""

import uuid

import sqlalchemy as sa
from sqlalchemy import Boolean, DateTime, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class AbuseAlert(Base):
    __tablename__ = "abuse_alerts"
    __table_args__ = (
        Index("ix_abuse_alerts_created_at", "created_at"),
        Index("ix_abuse_alerts_ip_hash", "ip_hash"),
        Index("ix_abuse_alerts_reviewed", "reviewed"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
        server_default=sa.text("gen_random_uuid()"),
    )
    ip_hash: Mapped[str] = mapped_column(String(32), nullable=False)
    ip_masked: Mapped[str] = mapped_column(String(64), nullable=False)
    user_agent: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reasons: Mapped[list] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'[]'::jsonb"),
        default=list,
    )
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    full_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )
    distinct_detail_paths: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )
    request_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0"
    )
    window_seconds: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="600"
    )
    path_counts: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'{}'::jsonb"),
        default=dict,
    )
    reviewed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=sa.false(), default=False
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
