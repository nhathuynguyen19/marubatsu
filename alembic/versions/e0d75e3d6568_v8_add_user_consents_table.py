"""v8: bảng bằng chứng đồng ý khi đăng ký (audit pháp lý — lỗi đỏ)

Revision ID: e0d75e3d6568
Revises: 56fe837f68c1
Create Date: 2026-12-10 23:10:00

- API đăng ký phải nhận và lưu cờ đồng ý, thiếu thì từ chối; bằng
  chứng gồm: ai (user_id), thời điểm (consented_at), mục đích
  (purpose), phiên bản chính sách (policy_version). Bảng riêng
  `user_consents` (1 dòng / 1 lần đồng ý) để giữ lịch sử khi user
  đồng ý lại lúc chính sách đổi phiên bản.
- KHÔNG backfill cho user cũ: user đăng ký trước khi có cơ chế này
  thì không có bản ghi — KHÔNG bịa bằng chứng đồng ý. Họ ở trạng
  thái "chưa có bằng chứng đồng ý"; việc có hỏi đồng ý lại khi đăng
  nhập không do migration này quyết.
- Downgrade: xóa bảng (bằng chứng lưu từ V8 trở đi sẽ mất theo —
  chỉ dùng khi rollback ngay sau deploy, chưa có dữ liệu thật).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'e0d75e3d6568'
down_revision: Union[str, None] = '56fe837f68c1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'user_consents',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('user_id', sa.UUID(), nullable=False),
        sa.Column('purpose', sa.String(length=200), nullable=False),
        sa.Column('policy_version', sa.String(length=50), nullable=False),
        sa.Column(
            'consented_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('now()'),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ['user_id'], ['users.id'], ondelete='CASCADE'
        ),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(
        'ix_user_consents_user_id', 'user_consents', ['user_id']
    )


def downgrade() -> None:
    op.drop_index('ix_user_consents_user_id', table_name='user_consents')
    op.drop_table('user_consents')
