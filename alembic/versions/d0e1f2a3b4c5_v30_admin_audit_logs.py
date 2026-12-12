"""V30 bang admin_audit_logs (Admin giai doan A)."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "d0e1f2a3b4c5"
down_revision = "c9d0e1f2a3b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "admin_audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("actor_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("action", sa.String(50), nullable=False),
        sa.Column("entity_type", sa.String(50), nullable=False),
        sa.Column("entity_id", sa.String(100), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("details", postgresql.JSONB(), nullable=False,
                  server_default=sa.text("'{}'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_admin_audit_created", "admin_audit_logs",
                    ["created_at"])
    op.create_index("ix_admin_audit_entity", "admin_audit_logs",
                    ["entity_type", "entity_id"])
    op.create_index("ix_admin_audit_actor", "admin_audit_logs",
                    ["actor_id"])


def downgrade() -> None:
    op.drop_index("ix_admin_audit_actor", table_name="admin_audit_logs")
    op.drop_index("ix_admin_audit_entity", table_name="admin_audit_logs")
    op.drop_index("ix_admin_audit_created", table_name="admin_audit_logs")
    op.drop_table("admin_audit_logs")
