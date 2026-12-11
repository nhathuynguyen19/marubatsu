"""V24 selected_lesson_ids cot top-level trang thai hoc."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e5f6a7b8c9d0"
down_revision = "d3e4f5a6b7c8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "user_study_state",
        sa.Column(
            "selected_lesson_ids", postgresql.JSONB(), nullable=True
        ),
    )


def downgrade() -> None:
    op.drop_column("user_study_state", "selected_lesson_ids")
