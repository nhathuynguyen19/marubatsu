"""V34 abuse_alerts: cảnh báo tải dữ liệu bất thường (chống crawl).

Truy vết tối thiểu riêng tư: ip_hash HMAC + dải mạng đã che, không IP
thô. Gắn audit trigger V32 nếu hàm đã có (production).
Rollback: drop trigger/bảng (mất lịch sử cảnh báo, không đụng dữ liệu học).
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "b34c5d6e7f8a"
down_revision = "a33b4c5d6e7f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "abuse_alerts",
        sa.Column(
            "id", postgresql.UUID(as_uuid=True), primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("ip_hash", sa.String(32), nullable=False),
        sa.Column("ip_masked", sa.String(64), nullable=False),
        sa.Column("user_agent", sa.String(120), nullable=True),
        sa.Column(
            "reasons", postgresql.JSONB(), nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column(
            "full_count", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column(
            "distinct_detail_paths", sa.Integer(), nullable=False,
            server_default="0",
        ),
        sa.Column(
            "request_count", sa.Integer(), nullable=False,
            server_default="0",
        ),
        sa.Column(
            "window_seconds", sa.Integer(), nullable=False,
            server_default="600",
        ),
        sa.Column(
            "path_counts", postgresql.JSONB(), nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "reviewed", sa.Boolean(), nullable=False,
            server_default=sa.false(),
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_abuse_alerts_created_at", "abuse_alerts", ["created_at"]
    )
    op.create_index("ix_abuse_alerts_ip_hash", "abuse_alerts", ["ip_hash"])
    op.create_index("ix_abuse_alerts_reviewed", "abuse_alerts", ["reviewed"])
    op.execute(
        """
        DO $$
        BEGIN
          IF EXISTS (SELECT 1 FROM pg_proc
                     WHERE proname = 'db_audit_trigger') THEN
            EXECUTE 'CREATE TRIGGER trg_db_audit_abuse_alerts '
              'AFTER INSERT OR UPDATE OR DELETE ON abuse_alerts '
              'FOR EACH ROW EXECUTE FUNCTION '
              'public.db_audit_trigger(''id'')';
          END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS trg_db_audit_abuse_alerts ON abuse_alerts"
    )
    op.drop_index("ix_abuse_alerts_reviewed", "abuse_alerts")
    op.drop_index("ix_abuse_alerts_ip_hash", "abuse_alerts")
    op.drop_index("ix_abuse_alerts_created_at", "abuse_alerts")
    op.drop_table("abuse_alerts")
