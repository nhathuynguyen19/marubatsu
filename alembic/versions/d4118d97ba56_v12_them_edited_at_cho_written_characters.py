"""v12: thêm edited_at cho written_characters (khuyến nghị (ii) — anh chọn 11/12 07:07)

Revision ID: d4118d97ba56
Revises: 52ff3abba15b
Create Date: 2026-12-11 07:15:00

- Version nhóm written_characters (đánh giá 06:33, anh chọn (ii)
  11/12 07:07): KHÔNG dùng hash nội dung; làm hẳn migration thêm
  `edited_at` cho bảng written_characters, rồi tính version bằng
  timestamp-max như 7 nhóm kia — thống nhất với quyết Q8 (V11) cho
  kanji + foundations.
- Thêm `edited_at timestamptz NULL` cho bảng. Backfill bằng một
  thời điểm migration duy nhất cho mọi dòng hiện có (như V5 đã làm
  cho 4 bảng, V11 đã làm cho 2 bảng), để version có ý nghĩa ngay
  sau khi nâng cấp mà không cần seed lại.
- Downgrade: xóa cột (như V5, V11 đã làm).
- Chuỗi migration: V7 -> V8 (PR #18, e0d75e3d6568) -> V9 (kanji,
  d149cdb57a1c) -> V10 (Q2, ce0658122233) -> V11 (Q8, 52ff3abba15b)
  -> V12 (written_characters, d4118d97ba56).
- Lưu ý: migration (A) (custom_words.word_id, nhánh Đ16 điểm 5)
  nối từ V10 trên nhánh riêng — khi cả V11/V12/(A) hạ cánh sẽ có
  2 head nếu không nối lại; nhánh nào merge sau phải nối lại
  down_revision theo thứ tự V10 -> V11 -> V12 -> (A) (hoặc tương
  đương).
"""
from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = 'd4118d97ba56'
down_revision: Union[str, None] = '52ff3abba15b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('written_characters', sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True))
    # Backfill: một thời điểm duy nhất cho mọi dòng hiện có — version
    # sau migration bằng thời điểm này cho nhóm (như V5, V11 đã làm).
    ts = datetime.now(timezone.utc)
    op.execute(
        sa.text("UPDATE written_characters SET edited_at = :ts").bindparams(ts=ts)
    )


def downgrade() -> None:
    op.drop_column('written_characters', 'edited_at')
