"""v2: refresh_tokens (Đ8) + users.role (Đ15 sửa đổi), bỏ word_overrides (Đ24)

Revision ID: c163c3d482ca
Revises: 56e7b21bd64e
Create Date: 2026-12-09 10:55:00

- Đ8 (09/12 ~09:21): refresh token ra bảng riêng ``refresh_tokens``
  (1 dòng / máy-trình duyệt); bỏ 2 cột refresh trên ``users``.
- Đ15 sửa đổi (09/12 ~10:05): thêm ``users.role`` VARCHAR(10)
  NOT NULL DEFAULT 'user' + CHECK (user, admin).
- Đ24 (09/12 ~10:35): bỏ hẳn bảng ``word_overrides`` (bỏ override).

LƯU Ý MẤT DỮ LIỆU: upgrade XÓA bảng ``word_overrides`` và 2 cột
refresh trên ``users`` — theo chủ trương dữ liệu làm mới hoàn toàn
(không migration dữ liệu cũ). Downgrade tạo lại cấu trúc rỗng.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'c163c3d482ca'
down_revision: Union[str, None] = '56e7b21bd64e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Đ8: bỏ 2 cột refresh trên users (kèm index của refresh_token_hash).
    op.drop_index(op.f('ix_users_refresh_token_hash'), table_name='users')
    op.drop_column('users', 'refresh_token_hash')
    op.drop_column('users', 'refresh_token_expired_at')
    # Đ15 sửa đổi: thêm cột role (server_default để hàng đã có nhận 'user').
    op.add_column('users', sa.Column('role', sa.String(length=10), server_default=sa.text("'user'"), nullable=False))
    op.create_check_constraint('ck_users_role', 'users', "role IN ('user', 'admin')")
    # Đ8: bảng refresh_tokens riêng.
    op.create_table('refresh_tokens',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('device_label', sa.String(length=100), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_used_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash')
    )
    # Đ24: bỏ hẳn bảng word_overrides.
    op.drop_table('word_overrides')


def downgrade() -> None:
    # Đ24 ngược: tạo lại bảng word_overrides rỗng (đúng định nghĩa V1).
    op.create_table('word_overrides',
    sa.Column('id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('word_id', sa.UUID(), nullable=False),
    sa.Column('word', sa.String(length=50), nullable=False),
    sa.Column('reading', sa.String(length=50), nullable=False),
    sa.Column('meaning', sa.String(length=200), nullable=True),
    sa.Column('edited_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('is_activated', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], ),
    sa.ForeignKeyConstraint(['word_id'], ['words.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('user_id', 'word_id', name='uq_word_overrides_user_word')
    )
    # Đ8 ngược: bỏ bảng refresh_tokens.
    op.drop_table('refresh_tokens')
    # Đ15 sửa đổi ngược: bỏ CHECK + cột role.
    op.drop_constraint('ck_users_role', 'users', type_='check')
    op.drop_column('users', 'role')
    # Đ8 ngược: tạo lại 2 cột refresh trên users (kèm index cũ).
    op.add_column('users', sa.Column('refresh_token_hash', sa.String(length=64), nullable=True))
    op.add_column('users', sa.Column('refresh_token_expired_at', sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f('ix_users_refresh_token_hash'), 'users', ['refresh_token_hash'], unique=False)
