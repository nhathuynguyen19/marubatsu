"""v20: them page cho feedbacks

Revision ID: 4d0fbf4f97bd
Revises: 1c44ec028130
Create Date: 2026-12-11

- Chu tich giao 11/12 ~16:10 lam that tinh nang gop y: bang
  feedbacks can du nguoi gui (user_id, da co tu V4), thoi gian
  (created_at, da co), noi dung (content, da co), trang gui gop y
  (chua co), trang thai (status, da co).
- Them feedbacks.page VARCHAR(255) NULL: duong dan trang user dang
  o khi gui gop y (vd /study, /grammar) de admin biet gop y thuoc
  trang nao; dong cu de NULL (khong biet trang). Index loc theo
  trang cho danh sach admin.
- Khong xoa/sua du lieu cu. Downgrade: xoa index + cot page.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4d0fbf4f97bd'
down_revision: Union[str, None] = '1c44ec028130'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'feedbacks',
        sa.Column('page', sa.String(length=255), nullable=True),
    )
    op.create_index('ix_feedbacks_page', 'feedbacks', ['page'])


def downgrade() -> None:
    op.drop_index('ix_feedbacks_page', table_name='feedbacks')
    op.drop_column('feedbacks', 'page')
