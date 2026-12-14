"""V35: lựa chọn ẩn khỏi bảng xếp hạng (Chủ tịch duyệt 14/12).

ranking_public NULL = mặc định hiện công khai (Chủ tịch chốt
14/12/2026); tài khoản cũ/mới đều hiện cho tới khi người dùng tự
tắt trong Hồ sơ. False = ẩn tên/ảnh/điểm khỏi bảng + league công
khai, điểm riêng vẫn giữ. Không backfill: NULL đã là mặc định hiện.
"""

import sqlalchemy as sa
from alembic import op

revision = "c35d6e7f8a9b"
down_revision = "b34c5d6e7f8a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("ranking_public", sa.Boolean(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("users", "ranking_public")
