"""v15: current_course_id/current_lesson_id cho user_study_state

Revision ID: b7c4d9e2f1a3
Revises: 5283fc72db80
Create Date: 2026-12-11

- Giam doc Backend giao 11/12: profile/trang Hoc tai khoa/bai dang
  hoc truoc tu user state — them cot current_course_id (FK courses)
  va current_lesson_id (FK lessons) NULL duoc vao user_study_state,
  thay vi chi nam trong checkpoint JSON. API ghi khi doi khoa/bai
  (PUT /study/states/{scope} + sync push), doc state tra kem.
- Backfill tu checkpoint JSON hien co (course_id/lesson_id) neu
  trung khoa/bai that; checkpoint cu van giu nguyen tuong thich.
- Downgrade: xoa 2 cot.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7c4d9e2f1a3'
down_revision: Union[str, None] = '5283fc72db80'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'user_study_state',
        sa.Column(
            'current_course_id',
            sa.UUID(),
            sa.ForeignKey('courses.id'),
            nullable=True,
        ),
    )
    op.add_column(
        'user_study_state',
        sa.Column(
            'current_lesson_id',
            sa.UUID(),
            sa.ForeignKey('lessons.id'),
            nullable=True,
        ),
    )
    # Backfill tu checkpoint JSON, chi khi khoa/bai ton tai that.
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
    op.drop_column('user_study_state', 'current_lesson_id')
    op.drop_column('user_study_state', 'current_course_id')
