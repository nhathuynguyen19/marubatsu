"""v17: them grammar_course_id + grammar_lesson_id cho user_study_state

Revision ID: 90db2c458de4
Revises: f11c23c0fffd
Create Date: 2026-12-11

- Chu tich giao 11/12 ~15:59: user_study_state them 2 truong khoa,
  bai cua tab Ngu phap de lan sau chi tai du lieu ngu phap cua
  khoa/bai dang chon; khong chon thi mac dinh bo loc tat ca.
- Cot UUID NULL, FK sang courses.id/lessons.id ON DELETE SET NULL
  + index, cung quy uoc V15 (current_course_id/current_lesson_id
  cua tab Hoc). NULL = chua chon = loc tat ca, dung mac dinh Chu
  tich chot.
- Khong backfill: truoc day tab Ngu phap chua luu khoa/bai dang
  chon o dau (checkpoint JSON la cua tab Hoc), dong cu de NULL.
  Khong xoa/sua du lieu cu.
- Downgrade: xoa index, FK, 2 cot.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '90db2c458de4'
down_revision: Union[str, None] = 'f11c23c0fffd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'user_study_state',
        sa.Column('grammar_course_id', postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        'user_study_state',
        sa.Column('grammar_lesson_id', postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        'fk_user_study_state_grammar_course_id',
        'user_study_state',
        'courses',
        ['grammar_course_id'],
        ['id'],
        ondelete='SET NULL',
    )
    op.create_foreign_key(
        'fk_user_study_state_grammar_lesson_id',
        'user_study_state',
        'lessons',
        ['grammar_lesson_id'],
        ['id'],
        ondelete='SET NULL',
    )
    op.create_index(
        'ix_user_study_state_grammar_course_id',
        'user_study_state',
        ['grammar_course_id'],
    )
    op.create_index(
        'ix_user_study_state_grammar_lesson_id',
        'user_study_state',
        ['grammar_lesson_id'],
    )


def downgrade() -> None:
    op.drop_index(
        'ix_user_study_state_grammar_lesson_id', table_name='user_study_state'
    )
    op.drop_index(
        'ix_user_study_state_grammar_course_id', table_name='user_study_state'
    )
    op.drop_constraint(
        'fk_user_study_state_grammar_lesson_id',
        'user_study_state',
        type_='foreignkey',
    )
    op.drop_constraint(
        'fk_user_study_state_grammar_course_id',
        'user_study_state',
        type_='foreignkey',
    )
    op.drop_column('user_study_state', 'grammar_lesson_id')
    op.drop_column('user_study_state', 'grammar_course_id')
