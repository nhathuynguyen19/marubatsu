"""v19: them sidebar_is_collapsed cho user_study_state

Revision ID: 1c44ec028130
Revises: b6332c59e8d0
Create Date: 2026-12-11

- Chu tich giao 11/12 ~16:09: user_study_state them truong sidebar
  thu gon (danh cho may tinh) de tai lai trang thi sidebar giu
  nguyen trang thai an/hien nhu lan truoc.
- Cot BOOLEAN NOT NULL DEFAULT false (mac dinh mo rong); dong cu
  nhan false, khong mat du lieu.
- Downgrade: xoa cot.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '1c44ec028130'
down_revision: Union[str, None] = 'b6332c59e8d0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'user_study_state',
        sa.Column(
            'sidebar_is_collapsed',
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column('user_study_state', 'sidebar_is_collapsed')
