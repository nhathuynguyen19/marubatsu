"""v4: thêm bảng feedbacks (phản hồi của user gửi cho admin)

Revision ID: ccca12db580e
Revises: 1a6fbfb29a04
Create Date: 2026-12-10 12:22:00

- Anh giao 10/12 ~12:20 (qua thư ký): bảng feedbacks (bảng thứ 18,
  sau 17 bảng Database v2) + API feedback (gửi feedback, xem danh
  sách cho admin). Bảng này làm trước để Code Business làm API trên
  nền V4; file đặc tả (database-v2.dbml / 02-database-v2.md) đồng bộ
  sau, do giám đốc phối hợp — migration này KHÔNG sửa file đặc tả.
- Thiết kế: id UUID PK, mặc định DB gen_random_uuid(); user_id NULL
  được, FK users.id ON DELETE SET NULL (feedback còn lại khi tài
  khoản bị xóa vật lý); type CHECK (bug, suggestion, question,
  other); content TEXT (giới hạn 5000 ký tự ở tầng API); status
  CHECK (new, in_progress, resolved, closed), mặc định new;
  admin_reply TEXT NULL; created_at / updated_at TIMESTAMPTZ mặc
  định now(). Index: user_id, status, created_at DESC.
- Downgrade: xóa bảng feedbacks — chỉ chạy được khi không còn dữ
  liệu feedback cần giữ (bảng mới, chưa có dữ liệu lúc tạo).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'ccca12db580e'
down_revision: Union[str, None] = '1a6fbfb29a04'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('feedbacks',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=True),
    sa.Column('type', sa.String(length=20), nullable=False),
    sa.Column('content', sa.Text(), nullable=False),
    sa.Column('status', sa.String(length=20), server_default=sa.text("'new'"), nullable=False),
    sa.Column('admin_reply', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('new', 'in_progress', 'resolved', 'closed')", name='ck_feedbacks_status'),
    sa.CheckConstraint("type IN ('bug', 'suggestion', 'question', 'other')", name='ck_feedbacks_type'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_feedbacks_created_at_desc', 'feedbacks', [sa.literal_column('created_at DESC')], unique=False)
    op.create_index('ix_feedbacks_status', 'feedbacks', ['status'], unique=False)
    op.create_index('ix_feedbacks_user_id', 'feedbacks', ['user_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_feedbacks_user_id', table_name='feedbacks')
    op.drop_index('ix_feedbacks_status', table_name='feedbacks')
    op.drop_index('ix_feedbacks_created_at_desc', table_name='feedbacks')
    op.drop_table('feedbacks')
