"""V27 avatar_url Text cho du phong data URI khi R2 chua cau hinh."""

from alembic import op
import sqlalchemy as sa

revision = "b8c9d0e1f2a3"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "users",
        "avatar_url",
        type_=sa.Text(),
        existing_type=sa.String(length=2048),
        existing_nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "users",
        "avatar_url",
        type_=sa.String(length=2048),
        existing_type=sa.Text(),
        existing_nullable=True,
    )
