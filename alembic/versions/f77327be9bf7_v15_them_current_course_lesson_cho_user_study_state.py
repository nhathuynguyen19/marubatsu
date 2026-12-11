"""v15: them current_course_id + current_lesson_id cho user_study_state

Revision ID: f77327be9bf7
Revises: 5283fc72db80
Create Date: 2026-12-11

- Chu tich giao 11/12 ~15:48: trang Hoc doc user state de biet
  dang o khoa nao, bai nao roi tai truoc dung bai do tu cache,
  hien ngay khoa/bai do truoc khi tai het. Bang user_study_state
  chua co truong rieng cho khoa/bai (vi tri nam trong checkpoint
  JSON) nen them 2 cot current_course_id/current_lesson_id, cap
  nhat moi khi doi khoa/bai (phan API/frontend lam tiep).
- Cot UUID NULL, FK sang courses.id/lessons.id ON DELETE SET NULL
  (khoa/bai bi xoa thi vi tri resume trong, khong xoa dong state,
  khong mat tien do). Khac current_word_id (khong FK vi deck gom
  ca tu tu tao, V3): khoa/bai chi thuoc 1 bang nen FK duoc.
- Backfill tu checkpoint JSON hien co: checkpoint.course_id /
  lesson_id la UUID cua catalog (frontend ghi curCourse.id /
  curLesson.id); chi dien khi khop dong that trong courses/lessons,
  gia tri la/thieu thi de NULL. Khong xoa/sua checkpoint cu.
- Downgrade: xoa index, FK, 2 cot (checkpoint JSON van con nguyen
  nen vi tri hoc khong mat).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'f77327be9bf7'
down_revision: Union[str, None] = '5283fc72db80'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'user_study_state',
        sa.Column('current_course_id', postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        'user_study_state',
        sa.Column('current_lesson_id', postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        'fk_user_study_state_current_course_id',
        'user_study_state',
        'courses',
        ['current_course_id'],
        ['id'],
        ondelete='SET NULL',
    )
    op.create_foreign_key(
        'fk_user_study_state_current_lesson_id',
        'user_study_state',
        'lessons',
        ['current_lesson_id'],
        ['id'],
        ondelete='SET NULL',
    )
    op.create_index(
        'ix_user_study_state_current_course_id',
        'user_study_state',
        ['current_course_id'],
    )
    op.create_index(
        'ix_user_study_state_current_lesson_id',
        'user_study_state',
        ['current_lesson_id'],
    )
    # Backfill tu checkpoint JSON; chi dien khi khop dong that.
    op.execute(
        """
        UPDATE user_study_state AS s
        SET current_course_id = c.id
        FROM courses AS c
        WHERE s.checkpoint ->> 'course_id' = c.id::text
        """
    )
    op.execute(
        """
        UPDATE user_study_state AS s
        SET current_lesson_id = l.id
        FROM lessons AS l
        WHERE s.checkpoint ->> 'lesson_id' = l.id::text
        """
    )


def downgrade() -> None:
    op.drop_index(
        'ix_user_study_state_current_lesson_id', table_name='user_study_state'
    )
    op.drop_index(
        'ix_user_study_state_current_course_id', table_name='user_study_state'
    )
    op.drop_constraint(
        'fk_user_study_state_current_lesson_id',
        'user_study_state',
        type_='foreignkey',
    )
    op.drop_constraint(
        'fk_user_study_state_current_course_id',
        'user_study_state',
        type_='foreignkey',
    )
    op.drop_column('user_study_state', 'current_lesson_id')
    op.drop_column('user_study_state', 'current_course_id')
