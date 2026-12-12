"""V27 Kiến thức nền: slug/summary/tags/level/sort_order/search_keywords.

Nối sau V26 (a7b8c9d0e1f2, group_name). Bỏ `category` theo chốt Thư ký
17:49 12/12/2026 (trùng trục group_name). slug là định danh nội bộ ổn
định cho seed idempotent, chưa công bố URL/SEO riêng.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a27b8c9d0e1f"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "grammar_foundations",
        sa.Column("slug", sa.String(120), nullable=True),
    )
    op.add_column(
        "grammar_foundations",
        sa.Column("summary", sa.Text(), nullable=True),
    )
    op.add_column(
        "grammar_foundations",
        sa.Column(
            "tags",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "grammar_foundations",
        sa.Column("level", sa.String(10), nullable=True),
    )
    op.add_column(
        "grammar_foundations",
        sa.Column(
            "sort_order",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(
        "grammar_foundations",
        sa.Column("search_keywords", sa.Text(), nullable=True),
    )
    op.create_check_constraint(
        "ck_grammar_foundations_level",
        "grammar_foundations",
        "level IS NULL OR level IN ('A1', 'A2')",
    )
    op.create_index(
        "uq_grammar_foundations_slug",
        "grammar_foundations",
        ["slug"],
        unique=True,
        postgresql_where=sa.text("slug IS NOT NULL"),
    )
    op.create_index(
        "ix_grammar_foundations_group_sort",
        "grammar_foundations",
        ["group_name", "sort_order"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_grammar_foundations_group_sort",
        table_name="grammar_foundations",
    )
    op.drop_index(
        "uq_grammar_foundations_slug",
        table_name="grammar_foundations",
    )
    op.drop_constraint(
        "ck_grammar_foundations_level",
        "grammar_foundations",
        type_="check",
    )
    for column in (
        "search_keywords",
        "sort_order",
        "level",
        "tags",
        "summary",
        "slug",
    ):
        op.drop_column("grammar_foundations", column)
