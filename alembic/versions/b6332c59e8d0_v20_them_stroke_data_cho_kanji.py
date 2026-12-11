"""v20: them stroke_data cho kanji, backfill 837 tu written_characters

Revision ID: b6332c59e8d0
Revises: 1c44ec028130
Create Date: 2026-12-11

- Chu tich bao 11/12 ~16:00 kanji thieu net: bang kanji chi co
  on/kun/nghia/Han-Viet, khong co du lieu net de ve/viet o tab
  Kanji; net hien nam o written_characters.stroke_data (837 kanji
  du net, doi chieu production 837/837 khop, 0 rong).
- Them kanji.stroke_data JSONB, backfill tu written_characters
  theo character (character_type='kanji'), dong thoi dong dau
  edited_at=clock_timestamp() de version kanji tien len, client delta tai lai
  du lieu moi. Dong kanji nao khong co net nguon khop (fixture
  test/admin tao sau nay) thi dien '{}' = chua co net, de
  migration khong bao gio chan deploy; sau do dat NOT NULL.
- scripts/seed_kanji.py cap nhat kem: ghi stroke_data tu
  written_characters khi insert/update.
- Downgrade: xoa cot stroke_data (net goc van o written_characters).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'b6332c59e8d0'
down_revision: Union[str, None] = '1c44ec028130'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'kanji',
        sa.Column('stroke_data', postgresql.JSONB(), nullable=True),
    )
    op.execute(
        """
        UPDATE kanji AS k
        SET stroke_data = w.stroke_data,
            edited_at = clock_timestamp()
        FROM written_characters AS w
        WHERE w.character = k.character
          AND w.character_type = 'kanji'
        """
    )
    # Dòng không có nét nguồn khớp: '{}' = chưa có nét, tránh
    # migration chặn deploy vì SET NOT NULL.
    op.execute(
        """
        UPDATE kanji
        SET stroke_data = '{}'::jsonb,
            edited_at = clock_timestamp()
        WHERE stroke_data IS NULL
        """
    )
    op.alter_column('kanji', 'stroke_data', nullable=False)


def downgrade() -> None:
    op.drop_column('kanji', 'stroke_data')
