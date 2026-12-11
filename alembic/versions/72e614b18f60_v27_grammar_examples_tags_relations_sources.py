"""v27: grammar_points thêm nghĩa/công thức/lưu ý/thứ tự + tách bảng
ví dụ, nhãn, thể liên quan, nguồn.

Ngữ pháp lý tưởng (Chủ tịch chốt 11/12 ~21:14): thẻ chỉ hiện mẫu,
nghĩa, công thức, bấm mở chi tiết; ví dụ, nhãn, thể liên quan và
nguồn tách bảng riêng thay vì dồn JSON khó xem; nhãn lọc bấm được.

grammar_points thêm:
- meaning VARCHAR(255) NULL: nghĩa ngắn hiện trên thẻ.
- formula TEXT NULL: công thức (pattern giữ vai trò mẫu).
- note TEXT NULL: lưu ý.
- sort_order INTEGER NOT NULL DEFAULT 0: thứ tự trong bài/lưới.
- source_id UUID NULL FK grammar_sources: nguồn dữ liệu.

Bảng mới:
- grammar_sources: id, name VARCHAR(100) UNIQUE, url VARCHAR(2048).
- grammar_examples: id, grammar_point_id FK CASCADE, japanese TEXT,
  reading TEXT NULL, meaning TEXT NULL, sort_order, is_deleted,
  edited_at; index (grammar_point_id, sort_order).
  Backfill từ examples JSONB hiện tại (mảng chuỗi câu tiếng Nhật,
  357 ví dụ/113 điểm), sort_order theo thứ tự trong mảng.
- grammar_tags: id, name VARCHAR(100) UNIQUE, sort_order.
- grammar_point_tags: (grammar_point_id, tag_id) PK, FK CASCADE —
  nhãn lọc bấm được, một điểm nhiều nhãn.
- grammar_point_relations: (grammar_point_id,
  related_grammar_point_id) PK, relation VARCHAR(50) NULL —
  thể/điểm liên quan.

Cột examples JSONB cũ GIỮ NGUYÊN (không phá dữ liệu); API chuyển
sang đọc grammar_examples xong mới tính chuyện bỏ cột ở migration
sau. Downgrade bỏ bảng mới + cột mới, examples JSONB còn nguyên.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision: str = "72e614b18f60"
down_revision: Union[str, None] = "a7b8c9d0e1f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "grammar_sources",
        sa.Column("id", UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("url", sa.String(length=2048), nullable=True),
        sa.UniqueConstraint("name", name="uq_grammar_sources_name"),
    )
    op.add_column("grammar_points",
                  sa.Column("meaning", sa.String(length=255), nullable=True))
    op.add_column("grammar_points",
                  sa.Column("formula", sa.Text(), nullable=True))
    op.add_column("grammar_points",
                  sa.Column("note", sa.Text(), nullable=True))
    op.add_column("grammar_points",
                  sa.Column("sort_order", sa.Integer(), nullable=False,
                            server_default=sa.text("0")))
    op.add_column("grammar_points",
                  sa.Column("source_id", UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_grammar_points_source_id", "grammar_points", "grammar_sources",
        ["source_id"], ["id"],
    )

    op.create_table(
        "grammar_examples",
        sa.Column("id", UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("grammar_point_id", sa.String(length=38), nullable=False),
        sa.Column("japanese", sa.Text(), nullable=False),
        sa.Column("reading", sa.Text(), nullable=True),
        sa.Column("meaning", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False,
                  server_default=sa.text("0")),
        sa.Column("is_deleted", sa.Boolean(), nullable=False,
                  server_default=sa.false()),
        sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["grammar_point_id"], ["grammar_points.id"],
            name="fk_grammar_examples_point", ondelete="CASCADE",
        ),
    )
    op.create_index("ix_grammar_examples_point_sort", "grammar_examples",
                    ["grammar_point_id", "sort_order"])
    # Backfill ví dụ từ JSONB: mảng chuỗi, giữ thứ tự.
    op.execute(
        """
        INSERT INTO grammar_examples
            (id, grammar_point_id, japanese, sort_order, edited_at)
        SELECT gen_random_uuid(), gp.id, ex.value, ex.ordinality - 1,
               clock_timestamp()
        FROM grammar_points gp
        CROSS JOIN LATERAL jsonb_array_elements_text(
            CASE WHEN jsonb_typeof(gp.examples) = 'array'
                 THEN gp.examples ELSE '[]'::jsonb END
        ) WITH ORDINALITY AS ex(value, ordinality)
        WHERE btrim(ex.value) <> ''
        """
    )

    op.create_table(
        "grammar_tags",
        sa.Column("id", UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False,
                  server_default=sa.text("0")),
        sa.UniqueConstraint("name", name="uq_grammar_tags_name"),
    )
    op.create_table(
        "grammar_point_tags",
        sa.Column("grammar_point_id", sa.String(length=38), nullable=False),
        sa.Column("tag_id", UUID(as_uuid=True), nullable=False),
        sa.PrimaryKeyConstraint("grammar_point_id", "tag_id"),
        sa.ForeignKeyConstraint(
            ["grammar_point_id"], ["grammar_points.id"],
            name="fk_grammar_point_tags_point", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tag_id"], ["grammar_tags.id"],
            name="fk_grammar_point_tags_tag", ondelete="CASCADE",
        ),
    )
    op.create_index("ix_grammar_point_tags_tag", "grammar_point_tags",
                    ["tag_id"])
    op.create_table(
        "grammar_point_relations",
        sa.Column("grammar_point_id", sa.String(length=38), nullable=False),
        sa.Column("related_grammar_point_id", sa.String(length=38),
                  nullable=False),
        sa.Column("relation", sa.String(length=50), nullable=True),
        sa.PrimaryKeyConstraint("grammar_point_id",
                                "related_grammar_point_id"),
        sa.ForeignKeyConstraint(
            ["grammar_point_id"], ["grammar_points.id"],
            name="fk_grammar_relations_point", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["related_grammar_point_id"], ["grammar_points.id"],
            name="fk_grammar_relations_related", ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "grammar_point_id <> related_grammar_point_id",
            name="ck_grammar_relations_not_self",
        ),
    )


def downgrade() -> None:
    op.drop_table("grammar_point_relations")
    op.drop_index("ix_grammar_point_tags_tag", table_name="grammar_point_tags")
    op.drop_table("grammar_point_tags")
    op.drop_table("grammar_tags")
    op.drop_index("ix_grammar_examples_point_sort",
                  table_name="grammar_examples")
    op.drop_table("grammar_examples")
    op.drop_constraint("fk_grammar_points_source_id", "grammar_points",
                       type_="foreignkey")
    op.drop_column("grammar_points", "source_id")
    op.drop_column("grammar_points", "sort_order")
    op.drop_column("grammar_points", "note")
    op.drop_column("grammar_points", "formula")
    op.drop_column("grammar_points", "meaning")
    op.drop_table("grammar_sources")
