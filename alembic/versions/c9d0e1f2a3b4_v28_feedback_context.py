"""V28 feedback context_type/context_id cho nut gop y theo ngu canh."""

from alembic import op
import sqlalchemy as sa

revision = "c9d0e1f2a3b4"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("feedbacks", sa.Column("context_type", sa.String(50), nullable=True))
    op.add_column("feedbacks", sa.Column("context_id", sa.String(255), nullable=True))
    op.create_index("ix_feedbacks_context", "feedbacks", ["context_type", "context_id"])


def downgrade() -> None:
    op.drop_index("ix_feedbacks_context", table_name="feedbacks")
    op.drop_column("feedbacks", "context_id")
    op.drop_column("feedbacks", "context_type")
