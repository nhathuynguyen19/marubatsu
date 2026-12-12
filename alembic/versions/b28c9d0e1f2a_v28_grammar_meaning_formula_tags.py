"""V28 Ngữ pháp: meaning_vi/formula/notes/sort_order/search_keywords/
source_id + grammar_sources/examples/tags/point_tags/relations.

Nối sau V27 Kiến thức nền (a27b8c9d0e1f). Viết lại từ nhánh cũ
72e614b18f60 với tên cột đúng hợp đồng (meaning_vi/notes), bổ sung
search_keywords. Liên kết Kiến thức nền dùng bảng sẵn có
foundation_grammar_points (V1), không tạo bảng trùng
grammar_point_foundations.

Backfill grammar_examples từ examples JSONB (mảng chuỗi hoặc mảng
object), giữ thứ tự; cột examples JSONB cũ GIỮ NGUYÊN cho rollback.
Downgrade bỏ bảng/cột mới, JSONB còn nguyên.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "b28c9d0e1f2a"
down_revision = "a27b8c9d0e1f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "grammar_sources",
        sa.Column("id", UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("title", sa.String(250), nullable=False),
        sa.Column("url", sa.String(2048), nullable=True),
        sa.Column("accessed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.UniqueConstraint("title", name="uq_grammar_sources_title"),
    )
    for column in (
        sa.Column("meaning_vi", sa.Text(), nullable=True),
        sa.Column("formula", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False,
                  server_default=sa.text("0")),
        sa.Column("search_keywords", sa.Text(), nullable=True),
        sa.Column("source_id", UUID(as_uuid=True), nullable=True),
    ):
        op.add_column("grammar_points", column)
    op.create_foreign_key(
        "fk_grammar_points_source_id", "grammar_points",
        "grammar_sources", ["source_id"], ["id"],
    )
    op.create_index(
        "ix_grammar_points_course_sort", "grammar_points",
        ["course_id", "sort_order"],
    )

    op.create_table(
        "grammar_examples",
        sa.Column("id", UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("grammar_point_id", sa.String(38), nullable=False),
        sa.Column("sentence_jp", sa.Text(), nullable=False),
        sa.Column("reading", sa.Text(), nullable=True),
        sa.Column("meaning_vi", sa.Text(), nullable=True),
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
    op.create_index(
        "ix_grammar_examples_point_sort", "grammar_examples",
        ["grammar_point_id", "sort_order"],
    )
    # Backfill: phần tử chuỗi -> sentence_jp; object -> lấy khóa
    # sentence_jp/japanese/sentence + reading + meaning_vi/meaning.
    op.execute(
        """
        INSERT INTO grammar_examples
            (id, grammar_point_id, sentence_jp, reading, meaning_vi,
             sort_order, edited_at)
        SELECT gen_random_uuid(), gp.id,
               CASE WHEN jsonb_typeof(ex.value) = 'string'
                    THEN ex.value #>> '{}'
                    ELSE COALESCE(ex.value->>'sentence_jp',
                                  ex.value->>'japanese',
                                  ex.value->>'sentence', '')
               END,
               CASE WHEN jsonb_typeof(ex.value) = 'object'
                    THEN ex.value->>'reading' END,
               CASE WHEN jsonb_typeof(ex.value) = 'object'
                    THEN COALESCE(ex.value->>'meaning_vi',
                                  ex.value->>'meaning') END,
               ex.ordinality - 1, clock_timestamp()
        FROM grammar_points gp
        CROSS JOIN LATERAL jsonb_array_elements(
            CASE WHEN jsonb_typeof(gp.examples) = 'array'
                 THEN gp.examples ELSE '[]'::jsonb END
        ) WITH ORDINALITY AS ex(value, ordinality)
        WHERE btrim(CASE WHEN jsonb_typeof(ex.value) = 'string'
                         THEN ex.value #>> '{}'
                         ELSE COALESCE(ex.value->>'sentence_jp',
                                       ex.value->>'japanese',
                                       ex.value->>'sentence', '')
                    END) <> ''
        """
    )

    op.create_table(
        "grammar_tags",
        sa.Column("id", UUID(as_uuid=True), primary_key=True,
                  server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("slug", sa.String(120), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False,
                  server_default=sa.text("0")),
        sa.UniqueConstraint("name", name="uq_grammar_tags_name"),
        sa.UniqueConstraint("slug", name="uq_grammar_tags_slug"),
    )
    op.create_table(
        "grammar_point_tags",
        sa.Column("grammar_point_id", sa.String(38), nullable=False),
        sa.Column("grammar_tag_id", UUID(as_uuid=True), nullable=False),
        sa.PrimaryKeyConstraint("grammar_point_id", "grammar_tag_id"),
        sa.ForeignKeyConstraint(
            ["grammar_point_id"], ["grammar_points.id"],
            name="fk_grammar_point_tags_point", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["grammar_tag_id"], ["grammar_tags.id"],
            name="fk_grammar_point_tags_tag", ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_grammar_point_tags_tag", "grammar_point_tags",
        ["grammar_tag_id"],
    )
    op.create_table(
        "grammar_point_relations",
        sa.Column("grammar_point_id", sa.String(38), nullable=False),
        sa.Column("related_point_id", sa.String(38), nullable=False),
        sa.Column("relation", sa.String(50), nullable=True),
        sa.PrimaryKeyConstraint("grammar_point_id", "related_point_id"),
        sa.ForeignKeyConstraint(
            ["grammar_point_id"], ["grammar_points.id"],
            name="fk_grammar_relations_point", ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["related_point_id"], ["grammar_points.id"],
            name="fk_grammar_relations_related", ondelete="CASCADE",
        ),
        sa.CheckConstraint(
            "grammar_point_id <> related_point_id",
            name="ck_grammar_relations_not_self",
        ),
    )


def downgrade() -> None:
    op.drop_table("grammar_point_relations")
    op.drop_index(
        "ix_grammar_point_tags_tag", table_name="grammar_point_tags"
    )
    op.drop_table("grammar_point_tags")
    op.drop_table("grammar_tags")
    op.drop_index(
        "ix_grammar_examples_point_sort", table_name="grammar_examples"
    )
    op.drop_table("grammar_examples")
    op.drop_index(
        "ix_grammar_points_course_sort", table_name="grammar_points"
    )
    op.drop_constraint(
        "fk_grammar_points_source_id", "grammar_points",
        type_="foreignkey",
    )
    for column in (
        "source_id", "search_keywords", "sort_order", "notes",
        "formula", "meaning_vi",
    ):
        op.drop_column("grammar_points", column)
    op.drop_table("grammar_sources")
