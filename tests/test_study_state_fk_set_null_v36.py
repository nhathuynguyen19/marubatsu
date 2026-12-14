"""V36: FK current_course/lesson SET NULL + index (port V15 gốc).

Khóa exact-sequence phân xử cây cũ feedback-page/grammar-state/
username-cooldown: bản V15 vào dev/main thiếu ondelete/index so
bản gốc f77327be9bf7; V36 bổ sung, model phải khớp migration.
"""
from __future__ import annotations

from pathlib import Path

from app.models.users import UserStudyState

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = (
    ROOT
    / "alembic/versions/d36e7f8a9b0c_v36_study_state_current_fk_set_null.py"
)


def test_model_fk_set_null_named_and_indexed():
    table = UserStudyState.__table__
    for column in ("current_course_id", "current_lesson_id"):
        fks = list(table.c[column].foreign_keys)
        assert len(fks) == 1
        assert fks[0].ondelete == "SET NULL"
        assert fks[0].name == f"fk_user_study_state_{column}"
        assert f"ix_user_study_state_{column}" in {
            ix.name for ix in table.indexes
        }


def test_migration_v36_merges_v35_heads_and_set_null():
    text = MIGRATION.read_text(encoding="utf-8")
    assert "revision: str = 'd36e7f8a9b0c'" in text
    # Duong A release main: down_revision don ranking_public.
    assert "down_revision: Union[str, Sequence[str], None] = 'c35d6e7f8a9b'" in text
    assert "'c35d5e6f7a8b'," not in text
    assert "ondelete='SET NULL'" in text
    assert "fk_user_study_state_{column}" in text
    assert "ix_user_study_state_{column}" in text
    # Drop FK cũ theo pg_constraint vì tên FK inline không chắc.
    assert "pg_constraint" in text


def test_migration_v36_no_bind_param_inside_do_block():
    # Regression deploy 14/12: asyncpg InterfaceError server expects
    # 0 arguments khi bind :column trong DO $$.
    text = MIGRATION.read_text(encoding="utf-8")
    assert "bindparams" not in text
    assert ":column" not in text
