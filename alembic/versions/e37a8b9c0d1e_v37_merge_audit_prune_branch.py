"""V37: merge nhánh audit prune vào đồ thị migration main/dev.

Revision ID: e37a8b9c0d1e
Revises: d36e7f8a9b0c, c35d5e6f7a8b
Create Date: 2026-12-14

- Dev đã có V36 nối cả hai nhánh V35 (audit prune
  ``c35d5e6f7a8b`` + ranking_public ``c35d6e7f8a9b``).
- Main/production đã deploy V36 bản chỉ nối ranking_public.
  Nếu release audit prune chỉ cherry-pick migration V35 audit
  lên main, Alembic sẽ có hai head (V35 audit và V36) và đường
  upgrade từ production V36 không rõ ràng.
- Merge revision rỗng này nối V36 với V35 audit. Khi release
  lên main phải đi cùng migration V35 audit: production đang ở
  V36 sẽ chạy V35 audit (tạo hàm prune) rồi tới V37, còn một
  head duy nhất. Trên dev, V35 audit đã là tổ tiên của V36 nên
  V37 chỉ ghi mergepoint, không đổi schema/dữ liệu.
- Không đặt lịch prune, không xóa dữ liệu. Downgrade V37 trên
  dev chỉ quay về V36; trên main sau release, downgrade về V36
  sẽ gỡ nhánh audit theo đồ thị Alembic.
"""
from typing import Sequence, Union


revision: str = "e37a8b9c0d1e"
down_revision: Union[str, Sequence[str], None] = (
    "d36e7f8a9b0c",
    "c35d5e6f7a8b",
)
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Mergepoint rỗng: schema do V35 audit/V36 tạo."""


def downgrade() -> None:
    """Mergepoint rỗng: Alembic tự gỡ nhánh theo đồ thị."""
