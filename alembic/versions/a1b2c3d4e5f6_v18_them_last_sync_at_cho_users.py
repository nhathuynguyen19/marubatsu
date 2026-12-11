"""v18: them last_sync_at cho users

Revision ID: a1b2c3d4e5f6
Revises: 90db2c458de4
Create Date: 2026-12-11

- Giam doc Backend duyet 11/12: profile hien lan dong bo cuoi tren
  moi thiet bi, khong chi localStorage may nay.
- Cot DateTime NULL, ghi nen sau sync push thanh cong, throttle
  60 giay, khong chan phan hoi. NULL = chua dong bo lan nao.
- Khong backfill, khong xoa/sua du lieu cu.
- Downgrade: xoa cot.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, None] = '90db2c458de4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'users',
        sa.Column('last_sync_at', sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column('users', 'last_sync_at')
