"""v11: thêm edited_at cho kanji + grammar_foundations (Q8 cache server — anh duyệt 11/12 00:52:36)

Revision ID: 52ff3abba15b
Revises: ce0658122233
Create Date: 2026-12-11 06:40:00

- Q8 kế hoạch cache server (ke-hoach-cache-server.md §3.3): anh quyết
  11/12 00:52:36 — KHÔNG làm tạm thời bằng hash nội dung; làm hẳn
  migration thêm `edited_at` cho 2 bảng kanji + grammar_foundations,
  rồi tính version bằng timestamp-max như 5 nhóm kia.
- Thêm `edited_at timestamptz NULL` cho 2 bảng. Backfill bằng một
  thời điểm migration duy nhất cho cả 2 bảng (như V5 đã làm cho 4
  bảng), để version có ý nghĩa ngay sau khi nâng cấp mà không cần
  seed lại.
- `written_characters` KHÔNG nằm trong Q8 — không thêm cột ở đây
  (version của nó vẫn chưa quyết; hash chỉ là phương án dự phòng).
- Downgrade: xóa 2 cột (như V5 đã làm).
- Chuỗi migration: V7 -> V8 (PR #18, e0d75e3d6568) -> V9 (kanji,
  d149cdb57a1c) -> V10 (Q2, ce0658122233) -> V11 (Q8, 52ff3abba15b).
"""
from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '52ff3abba15b'
down_revision: Union[str, None] = 'ce0658122233'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('kanji', sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('grammar_foundations', sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True))
    # Backfill: một thời điểm duy nhất cho cả 2 bảng — version sau
    # migration bằng thời điểm này cho cả 2 nhóm (như V5 đã làm).
    ts = datetime.now(timezone.utc)
    for table in ('kanji', 'grammar_foundations'):
        op.execute(
            sa.text(f"UPDATE {table} SET edited_at = :ts").bindparams(ts=ts)
        )


def downgrade() -> None:
    op.drop_column('grammar_foundations', 'edited_at')
    op.drop_column('kanji', 'edited_at')
