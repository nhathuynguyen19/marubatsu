"""v5: thêm edited_at cho cache-delta (anh duyệt 10/12 15:48)

Revision ID: 24ef1494d38c
Revises: ccca12db580e
Create Date: 2026-12-10 16:40:00

- Cache-delta dùng timestamp-max làm version, không dùng hash nội
  dung: mỗi nhóm Kho có version = timestamp thay đổi mới nhất.
  Cần cột `edited_at` trên 4 bảng chưa có cột thời gian: courses,
  lessons, grammar_points, word_occurrences (words đã có edited_at
  từ V1). Backfill bằng một thời điểm migration duy nhất cho cả 4
  bảng, để version có ý nghĩa ngay sau khi nâng cấp mà không cần
  seed lại.
- Downgrade: xóa 4 cột (chỉ chạy khi không còn cần cache-delta).
"""
from datetime import datetime, timezone
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '24ef1494d38c'
down_revision: Union[str, None] = 'ccca12db580e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('courses', sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('lessons', sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('grammar_points', sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('word_occurrences', sa.Column('edited_at', sa.DateTime(timezone=True), nullable=True))
    # Backfill: một thời điểm duy nhất cho cả 4 bảng — version sau
    # migration bằng thời điểm này cho mọi nhóm (trừ words dùng
    # created_at đã có từ trước).
    ts = datetime.now(timezone.utc)
    for table in ('courses', 'lessons', 'grammar_points', 'word_occurrences'):
        op.execute(
            sa.text(f"UPDATE {table} SET edited_at = :ts").bindparams(ts=ts)
        )


def downgrade() -> None:
    op.drop_column('word_occurrences', 'edited_at')
    op.drop_column('grammar_points', 'edited_at')
    op.drop_column('lessons', 'edited_at')
    op.drop_column('courses', 'edited_at')
