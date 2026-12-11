"""V26 foundation group_name 15 nhom."""

import sqlalchemy as sa
from alembic import op

revision = "a7b8c9d0e1f2"
down_revision = "f6a7b8c9d0e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "grammar_foundations",
        sa.Column("group_name", sa.String(100), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("grammar_foundations", "group_name")
