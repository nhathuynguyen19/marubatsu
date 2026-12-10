"""v3: bỏ FK user_study_state.current_word_id -> words.id

Revision ID: 1a6fbfb29a04
Revises: c163c3d482ca
Create Date: 2026-12-10 11:00:00

- Quyết định 10/12 ~10:40 (anh quyết: lưu state học vào DB cho user
  có tài khoản): state lưu mỗi khi đổi khóa/bài/học từ nào đó, reload
  tải lại. Deck §4.2 gồm cả từ tự tạo nên ``current_word_id`` có thể
  là id từ Kho HOẶC id từ tự tạo — FK sang ``words.id`` chặn mất
  trường hợp từ tự tạo (ForeignKeyViolationError khi lưu state lúc
  đang học từ tự tạo). Một cột không FK được sang 2 bảng nên bỏ FK.
- Mất id trỏ tới cũng không lỗi: luật resume §4.6 — không tìm thấy
  từ trong deck mới thì bắt đầu từ đầu deck. Xóa hẳn từ Kho vẫn gỡ
  ``current_word_id`` về NULL trước (Đ25, code đã làm vậy).
- Downgrade: tạo lại FK — CHỈ chạy được khi không còn dòng nào trỏ
  tới id ngoài bảng words (vd sau khi đã xóa các state đó).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '1a6fbfb29a04'
down_revision: Union[str, None] = 'c163c3d482ca'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint(
        'user_study_state_current_word_id_fkey',
        'user_study_state',
        type_='foreignkey',
    )


def downgrade() -> None:
    op.create_foreign_key(
        'user_study_state_current_word_id_fkey',
        'user_study_state',
        'words',
        ['current_word_id'],
        ['id'],
    )
