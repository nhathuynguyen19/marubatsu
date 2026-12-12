"""V30 admin_audit_log — audit log thao tac quan tri (Admin giai doan A).

Noi sau V29 feedback context. Bang moi, khong sua du lieu cu.
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "d30e1f2a3b4c"
down_revision = "c9d0e1f2a3b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "admin_audit_log",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("target_type", sa.String(50), nullable=False),
        sa.Column("target_id", sa.String(255), nullable=True),
        sa.Column("summary", postgresql.JSONB(), nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("ip", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False,
                  server_default=sa.text("now()")),
    )
    op.create_index("ix_admin_audit_created_at", "admin_audit_log", ["created_at"])
    op.create_index("ix_admin_audit_actor", "admin_audit_log", ["actor_id"])
    op.create_index("ix_admin_audit_target", "admin_audit_log",
                    ["target_type", "target_id"])


def downgrade() -> None:
    op.drop_index("ix_admin_audit_target", table_name="admin_audit_log")
    op.drop_index("ix_admin_audit_actor", table_name="admin_audit_log")
    op.drop_index("ix_admin_audit_created_at", table_name="admin_audit_log")
    op.drop_table("admin_audit_log")
