"""Audit log mọi ghi database — bảng db_audit_log (V32).

Trigger Postgres (migration V32) ghi INSERT/UPDATE/DELETE trên mọi
bảng nghiệp vụ vào bảng này, cùng transaction với thay đổi gốc:
rollback thì không còn audit mồ côi, commit thì audit chắc chắn có.
Bắt cả SQL trực tiếp qua Supabase (source='database/unknown' khi
không có context), script seed/import (source do script đặt qua
app.audit_context.set_audit_context) và API (actor/request_id/IP/UA
do middleware + auth dependency đặt vào transaction-local setting).

before/after/diff là JSONB đã che secret ở tầng trigger
(password/token/secret/hash/authorization -> '[redacted]', email
che một phần, chuỗi dài cắt ngắn kèm độ dài gốc). Không endpoint
sửa/xóa; trigger guard chặn UPDATE/DELETE trên chính bảng audit
(trừ phiên bảo trì retention đặt app.audit_maintenance='on').
admin_audit_log (V30) giữ nguyên cho thao tác quản trị tầng app
(cache.reload, đọc audit nhạy cảm...), không gắn trigger ghi để
tránh đệ quy/nhiễu, nhưng cũng được guard chống sửa/xóa ở V32.
"""

import uuid

import sqlalchemy as sa
from sqlalchemy import (BigInteger, DateTime, Identity, Index,
                        String, Text, func)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class DbAuditLog(Base):
    __tablename__ = "db_audit_log"
    __table_args__ = (
        Index("ix_db_audit_created_at", "created_at"),
        Index("ix_db_audit_table_pk", "table_name", "row_pk", "created_at"),
        Index("ix_db_audit_actor", "actor_id", "created_at"),
        Index("ix_db_audit_request", "request_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4,
        server_default=sa.text("gen_random_uuid()"),
    )
    # Thứ tự đơn điệu: created_at=now() là giờ bắt đầu transaction
    # nên nhiều dòng cùng tx trùng timestamp; seq mới là thứ tự thật.
    seq: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), nullable=False, unique=True
    )
    created_at: Mapped[DateTime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    # INSERT / UPDATE / DELETE (TG_OP); change_kind phân biệt thêm
    # soft_delete / restore khi cột is_deleted đổi trạng thái.
    action: Mapped[str] = mapped_column(String(10), nullable=False)
    change_kind: Mapped[str] = mapped_column(String(20), nullable=False)
    schema_name: Mapped[str] = mapped_column(
        String(63), nullable=False, server_default="public"
    )
    table_name: Mapped[str] = mapped_column(String(63), nullable=False)
    # Khóa chính dạng text (ghép '|' nếu composite) + dạng JSONB.
    row_pk: Mapped[str | None] = mapped_column(String(512), nullable=True)
    row_pk_json: Mapped[dict] = mapped_column(
        JSONB, nullable=False, server_default=sa.text("'{}'::jsonb"),
        default=dict,
    )
    # Actor từ context app (không FK: log phải còn khi user bị xóa
    # cứng, và SQL trực tiếp không có actor). actor_role là roles
    # trong JWT lúc ghi (vd 'admin,user'), không suy từ DB.
    actor_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    actor_role: Mapped[str | None] = mapped_column(String(100), nullable=True)
    # api / script:<tên> / job:<tên> / database/unknown (SQL tay
    # không đặt context) / maintenance.
    source: Mapped[str] = mapped_column(
        String(100), nullable=False, server_default="database/unknown"
    )
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # Vai trò Postgres thật của kết nối (session_user) + txid để
    # gom mọi dòng cùng một transaction.
    db_user: Mapped[str | None] = mapped_column(String(63), nullable=True)
    txid: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    before: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    after: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # UPDATE: {cột: {"old": ..., "new": ...}} chỉ cột thay đổi.
    diff: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    changed_columns: Mapped[str | None] = mapped_column(Text, nullable=True)
