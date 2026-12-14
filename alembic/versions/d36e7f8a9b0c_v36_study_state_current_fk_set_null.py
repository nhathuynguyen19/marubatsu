"""v36: FK current_course/lesson ON DELETE SET NULL + index

Revision ID: d36e7f8a9b0c
Revises: c35d6e7f8a9b
Create Date: 2026-12-14

- Port tu nhanh cu V15 (f77327be9bf7, cay feedback-page/grammar-state/
  username-cooldown): ban V15 da vao dev/main (b7c4d9e2f1a3) tao FK
  inline khong ondelete va khong index; ban goc co FK dat ten
  fk_user_study_state_current_course/lesson_id ON DELETE SET NULL
  + 2 index ix_user_study_state_current_course/lesson_id.
- Khoa/bai bi xoa thi vi tri resume trong (SET NULL), khong chan
  xoa khoa/bai, khong xoa dong state/tien do. Cung quy uoc V17
  grammar_course/lesson da SET NULL.
- Ban release main (duong A packet 624-636): down_revision chi
  c35d6e7f8a9b (ranking_public) vi V35 audit prune c35d5e6f7a8b
  chua len main; dev giu ban gom 2 head, back-merge giu ban dev.
- Ten FK cu tren production khong chac (inline khong dat ten) nen
  drop theo pg_constraint tra dung cot, roi tao FK dat ten.
- Downgrade: bo index + FK SET NULL, tao lai FK thuong khong ten
  rieng (hanh vi truoc V36).
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'd36e7f8a9b0c'
down_revision: Union[str, Sequence[str], None] = 'c35d6e7f8a9b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_COLS = (
    ('current_course_id', 'courses'),
    ('current_lesson_id', 'lessons'),
)


def _drop_fk_on_column(column: str) -> None:
    # asyncpg khong nhan bind param trong DO $$ (server expects 0
    # arguments) nen inline ten cot da kiem duyet tu _COLS.
    assert column in {c for c, _ in _COLS}
    op.execute(
        sa.text(
            f"""
            DO $$
            DECLARE r record;
            BEGIN
              FOR r IN
                SELECT con.conname
                FROM pg_constraint con
                JOIN pg_class rel ON rel.oid = con.conrelid
                JOIN pg_attribute att
                  ON att.attrelid = rel.oid
                 AND att.attnum = ANY (con.conkey)
                WHERE rel.relname = 'user_study_state'
                  AND con.contype = 'f'
                  AND att.attname = '{column}'
              LOOP
                EXECUTE format(
                  'ALTER TABLE user_study_state DROP CONSTRAINT %I',
                  r.conname
                );
              END LOOP;
            END $$;
            """
        )
    )


def upgrade() -> None:
    for column, table in _COLS:
        _drop_fk_on_column(column)
        op.create_foreign_key(
            f'fk_user_study_state_{column}',
            'user_study_state',
            table,
            [column],
            ['id'],
            ondelete='SET NULL',
        )
        op.create_index(
            f'ix_user_study_state_{column}',
            'user_study_state',
            [column],
        )


def downgrade() -> None:
    for column, table in reversed(_COLS):
        op.drop_index(
            f'ix_user_study_state_{column}',
            table_name='user_study_state',
        )
        op.drop_constraint(
            f'fk_user_study_state_{column}',
            'user_study_state',
            type_='foreignkey',
        )
        op.create_foreign_key(
            None,
            'user_study_state',
            table,
            [column],
            ['id'],
        )
