"""v16: them course_id cho grammar_points, backfill tu bai

Revision ID: f11c23c0fffd
Revises: b7c4d9e2f1a3
Create Date: 2026-12-11

- Chu tich giao 11/12 ~15:53: grammar_points chua co truong khoa
  rieng, loc ngu phap theo khoa phai noi qua lessons; them cot
  course_id de loc/tim theo khoa truc tiep (phan API loc/tim lam
  tiep).
- lesson_id NOT NULL nen moi diem ngu phap deu co bai; backfill
  course_id = lessons.course_id cho toan bo 113 diem, sau do dat
  NOT NULL. FK sang courses.id (khong ondelete, theo quy uoc
  lesson_id/lessons.course_id) + index loc theo khoa.
- Khong xoa/sua du lieu cu. Downgrade: xoa index, FK, cot
  course_id (khoa van suy ra duoc tu lesson_id nhu truoc).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = 'f11c23c0fffd'
down_revision: Union[str, None] = 'b7c4d9e2f1a3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'grammar_points',
        sa.Column('course_id', postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.execute(
        """
        UPDATE grammar_points AS g
        SET course_id = l.course_id
        FROM lessons AS l
        WHERE g.lesson_id = l.id
        """
    )
    op.create_foreign_key(
        'fk_grammar_points_course_id',
        'grammar_points',
        'courses',
        ['course_id'],
        ['id'],
    )
    op.create_index(
        'ix_grammar_points_course_id',
        'grammar_points',
        ['course_id'],
    )
    op.alter_column('grammar_points', 'course_id', nullable=False)


def downgrade() -> None:
    op.drop_index('ix_grammar_points_course_id', table_name='grammar_points')
    op.drop_constraint(
        'fk_grammar_points_course_id',
        'grammar_points',
        type_='foreignkey',
    )
    op.drop_column('grammar_points', 'course_id')
