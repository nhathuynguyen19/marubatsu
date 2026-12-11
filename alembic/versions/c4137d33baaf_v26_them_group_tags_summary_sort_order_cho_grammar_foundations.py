"""v26: thêm group_name/tags/summary/sort_order cho grammar_foundations.

Kiến thức nền (Chủ tịch chốt 11/12 ~21:12): mỗi mục thuộc đúng một
nhóm chính trong 15 nhóm để xếp lưới, đồng thời có nhiều nhãn để
dropdown lọc không thiếu (vd Futsuukei thuộc nhóm Chia thể, nhãn
Động từ/Tính từ/Danh từ). Bảng cũ chỉ có topic/content/example,
thiếu trường lọc, sắp xếp và tóm tắt thẻ:

- group_name VARCHAR(100) NULL: nhóm chính, index lọc theo nhóm.
  NULL = chưa xếp nhóm (dòng cũ giữ nguyên, không mất dữ liệu).
- tags JSONB NOT NULL DEFAULT '[]': danh sách nhãn lọc.
- summary TEXT NULL: tóm tắt ngắn hiện trên thẻ lưới; content giữ
  vai trò chi tiết, tải khi bấm mở modal.
- sort_order INTEGER NOT NULL DEFAULT 0: thứ tự trong lưới/nhóm,
  index (group_name, sort_order).

Chỉ thêm cột + index, không xóa/sửa dữ liệu cũ. Downgrade bỏ
index + 4 cột.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "c4137d33baaf"
down_revision: Union[str, None] = "f6a7b8c9d0e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "grammar_foundations",
        sa.Column("group_name", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "grammar_foundations",
        sa.Column(
            "tags",
            JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "grammar_foundations",
        sa.Column("summary", sa.Text(), nullable=True),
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
    op.drop_column("grammar_foundations", "sort_order")
    op.drop_column("grammar_foundations", "summary")
    op.drop_column("grammar_foundations", "tags")
    op.drop_column("grammar_foundations", "group_name")
