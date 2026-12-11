"""v13: them word_id cho custom_words (A — Đ16 diem 5)

Revision ID: 50f7655b0956
Revises: d4118d97ba56
Create Date: 2026-12-11

- Đ16 diem 5 / Q2 link khong chen occurrence — anh CHON phuong an (A)
  11/12 ~07:05 (qua WhatsApp): them cot `word_id` UUID NULL (FK ->
  words.id) tren `custom_words`. Link rieng cua user = dong custom do
  (giu dong custom, dat word_id tro tu Kho, KHONG chen occurrence);
  admin link o nhanh (b) van chen occurrence (link chung).
- Khong backfill: dong custom hien co deu la tu rieng chua link nen
  word_id de NULL het.
- Downgrade: xoa cot (nhu V5/V10 da lam).
- Chuoi migration: ... -> V11 (Q8 edited_at kanji + foundations,
  52ff3abba15b, da merge) -> V12 (edited_at written_characters,
  d4118d97ba56, da merge 11/12 09:33) -> day. V12 merge truoc (A) nen
  down_revision da noi lai theo V12.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '50f7655b0956'
down_revision: Union[str, None] = 'd4118d97ba56'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "custom_words",
        sa.Column(
            "word_id",
            sa.UUID(),
            sa.ForeignKey("words.id"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("custom_words", "word_id")
