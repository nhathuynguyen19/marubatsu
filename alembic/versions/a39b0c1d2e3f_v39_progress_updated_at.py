"""V39 learning_progress.updated_at — pull hai máy theo mốc server.

Lệch số hai máy 15/12/2026: sync thường chỉ push, không pull
progress máy khác. Pull cần mốc server ghi dòng: last_marked_at là
giờ chấm trên máy, grade offline push chậm có last_marked_at cũ hơn
watermark máy kia nên delta theo last_marked_at sót vĩnh viễn.
Thêm updated_at (server ghi khi push/grade), backfill từ
last_marked_at, index (user_id, updated_at) cho pull.
Downgrade bỏ cột + index (mất watermark, code cũ không dùng cột).
"""

import sqlalchemy as sa
from alembic import op

revision = "a39b0c1d2e3f"
down_revision = "f38a9b0c1d2e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "learning_progress",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=True,
            server_default=sa.func.now(),
        ),
    )
    op.execute(
        "UPDATE learning_progress SET updated_at = last_marked_at "
        "WHERE updated_at IS NULL OR updated_at > last_marked_at"
    )
    op.create_index(
        "ix_learning_progress_user_updated",
        "learning_progress",
        ["user_id", "updated_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_learning_progress_user_updated",
        table_name="learning_progress",
    )
    op.drop_column("learning_progress", "updated_at")
