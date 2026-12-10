"""v7: backfill xác minh email cho tài khoản đã có từ trước (cổng đăng nhập)

Revision ID: 56fe837f68c1
Revises: 46bab03c1ecf
Create Date: 2026-12-10 19:45:00

- Đ6 đảo lại + anh chốt 2026-12-10 16:53: xác minh email CHỈ CHẶN
  ĐĂNG NHẬP. Tài khoản đăng ký từ nay phải bấm link xác minh mới
  đăng nhập được; nhưng tài khoản đã có từ trước khi có xác minh
  (đăng ký lúc Đ6 còn bỏ) không được bị khóa — migration này đánh
  dấu họ đã xác minh.
- Cột `users.email_verified_at` đã có từ V1 (nullable) nên không
  cần thêm cột — chỉ backfill dữ liệu: user nào chưa có mốc thì đặt
  bằng `created_at` của chính họ (mốc "đã xác minh từ lúc tạo tài
  khoản"), fallback `now()` nếu `created_at` NULL.
- Downgrade: không hoàn tác được dữ liệu (không phân biệt được user
  nào backfill, user nào xác minh thật) nên để trống có chủ ý.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '56fe837f68c1'
down_revision: Union[str, None] = '46bab03c1ecf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "UPDATE users "
        "SET email_verified_at = COALESCE(created_at, now()) "
        "WHERE email_verified_at IS NULL"
    )


def downgrade() -> None:
    # Không hoàn tác: không phân biệt được user backfill với user
    # xác minh thật qua link. Cột vẫn còn (V1) nên không cần xóa gì.
    pass
