"""v6: grace period 60 giây cho refresh token vừa xoay (anh chốt 10/12 16:49)

Revision ID: 46bab03c1ecf
Revises: 24ef1494d38c
Create Date: 2026-12-10 17:25:00

- Lỗi anh báo 16:05 ("đăng nhập xong vẫn hiện cần đăng nhập tiếp"):
  refresh xoay token dùng 1 lần — 2 tab (hoặc 1 refresh đang bay
  lúc tải lại trang) cùng refresh 1 token thì 1 bên 401 rồi frontend
  xóa phiên. Cách 1 đã chốt: sau khi xoay, giữ mã cũ còn hiệu lực
  trong 1 khoảng ngắn (grace period) — request mang mã cũ trong
  khoảng đó được xoay tiếp và nhận token mới thay vì 401.
- Thêm 2 cột NULL vào `refresh_tokens`: `previous_token_hash`
  (hash của token vừa bị thay thế) + `previous_token_expires_at`
  (hết grace = lúc xoay + 60 giây). Không backfill: phiên cũ chưa
  xoay lần nào thì previous NULL, hành vi như trước.
- Downgrade: xóa 2 cột (chỉ chạy khi không còn cần grace period).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '46bab03c1ecf'
down_revision: Union[str, None] = '24ef1494d38c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('refresh_tokens', sa.Column('previous_token_hash', sa.String(64), nullable=True))
    op.add_column('refresh_tokens', sa.Column('previous_token_expires_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('refresh_tokens', 'previous_token_expires_at')
    op.drop_column('refresh_tokens', 'previous_token_hash')
