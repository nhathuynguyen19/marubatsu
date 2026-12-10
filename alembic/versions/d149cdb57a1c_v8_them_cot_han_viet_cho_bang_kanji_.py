"""v8: thêm cột han_viet cho bảng kanji (seed kanji — anh duyệt 10/12 23:22)

Revision ID: d149cdb57a1c
Revises: 56fe837f68c1
Create Date: 2026-12-10 23:28:00

- Anh duyệt gỡ lệnh "DATA KHOAN SEED" riêng cho phần kanji (23:22
  10/12): dùng kanjidic2 để seed on/kun + nghĩa cho 837 chữ kanji;
  Hán-Việt dùng nguồn đã có trong repo, không tự bịa.
- Thêm cột `han_viet` (String(100), NULL) vào bảng `kanji` — NULL vì
  nguồn Hán-Việt hiện chỉ có 14 chữ mẫu (KANJI_SAMPLE ở tab Kanji);
  823 chữ còn lại để NULL, không bịa (xem scripts/seed_kanji.py).
- ĐÃ REBASE thành V9 (11/12, sau khi PR #18 merge vào `dev`): PR #18
  (bằng chứng đồng ý, revision `e0d75e3d6568`) đã merge trước (merge commit
  `383a4e7`), nên migration này đổi `down_revision` sang `e0d75e3d6568`
  (thành V9) theo đúng ghi chú trên — revision ID `d149cdb57a1c` giữ nguyên.
- Downgrade: xóa cột (chỉ dùng khi rollback ngay sau deploy, chưa có
  dữ liệu Hán-Việt thật).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd149cdb57a1c'
down_revision: Union[str, None] = 'e0d75e3d6568'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('kanji', sa.Column('han_viet', sa.String(100), nullable=True))


def downgrade() -> None:
    op.drop_column('kanji', 'han_viet')
