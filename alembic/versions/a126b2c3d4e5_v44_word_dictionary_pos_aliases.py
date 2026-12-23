"""V44 A126 additive word dictionary/POS/aliases (no data change).

Merges the three main heads (trial cherry-pick; dev used d42e3f4a5b6c) so the graph returns to a single head.
Downgrade drops only the new index/check/columns.
"""
import sqlalchemy as sa
from alembic import op

revision = "a126b2c3d4e5"
down_revision = ("c35d5e6f7a8b", "c35d6e7f8a9b", "e43a0b1c2d3e")
branch_labels = None
depends_on = None

_POS = ("noun,verb-1,verb-2,verb-3,i-adj,na-adj,adverb,pronoun,"
        "counter,name,expression,interjection,suffix,prefix,"
        "particle,conjunction,other")


def upgrade() -> None:
    op.add_column("words", sa.Column(
        "dictionary_form", sa.String(50), nullable=True))
    op.add_column("words", sa.Column(
        "dictionary_reading", sa.String(50), nullable=True))
    op.add_column("words", sa.Column(
        "part_of_speech", sa.String(20), nullable=True))
    op.add_column("words", sa.Column(
        "aliases", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_words_part_of_speech", "words",
        "part_of_speech IS NULL OR part_of_speech IN ("
        + ",".join(f"'{p}'" for p in _POS.split(",")) + ")")
    op.create_index(
        "ix_words_part_of_speech", "words", ["part_of_speech"])


def downgrade() -> None:
    op.drop_index("ix_words_part_of_speech", table_name="words")
    op.drop_constraint(
        "ck_words_part_of_speech", "words", type_="check")
    for col in ("aliases", "part_of_speech", "dictionary_reading",
                "dictionary_form"):
        op.drop_column("words", col)
