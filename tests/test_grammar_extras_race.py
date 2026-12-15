"""Regression race tag/nguồn ngữ pháp: thua race không thành 500.

Cùng lớp bug race IntegrityError #943-#952 (16/12/2026):
``replace_grammar_extras`` kiểm tag (name/slug unique) và nguồn
(title unique) trước rồi insert + flush; hai Admin/bấm đúp cùng tạo
điểm ngữ pháp với tag/nguồn mới giống nhau thì người thua ném
IntegrityError thô -> 500, hỏng cả mutation. Sau sửa rollback +
thử lại đúng một lần: lần hai thấy tag/nguồn người thắng và liên
kết như đường thường.

Mô phỏng race không cần Postgres: lần đầu replace_grammar_extras
ném IntegrityError đúng constraint thật (đồng thời gỡ điểm vừa
insert khỏi store như rollback DB thật), lần hai chạy bản gốc.
"""

from __future__ import annotations

import pytest
from sqlalchemy.exc import IntegrityError

from tests.world import run, seed_basic


def _integrity_error(constraint):
    orig = Exception(
        "duplicate key value violates unique constraint "
        f'"{constraint}"'
    )
    orig.constraint_name = constraint
    return IntegrityError(
        "INSERT INTO grammar_tags (name, slug) VALUES ($1, $2)",
        {},
        orig,
    )


def _race_extras(w, constraint="uq_grammar_tags_slug", *, always=False, remove_point=True):
    orig = w.grammar_points.replace_grammar_extras
    calls = {"n": 0}

    async def replace(point, **extras):
        calls["n"] += 1
        if always or calls["n"] == 1:
            # Rollback DB thật gỡ điểm chưa commit của người thua.
            if remove_point:
                w.store.table(type(point)).pop(point.id, None)
            raise _integrity_error(constraint)
        return await orig(point, **extras)

    w.grammar_points.replace_grammar_extras = replace
    return calls


def _create(w, **fields):
    return run(
        w.catalog.create_grammar_point(
            lesson_id=w.lesson_a1_l1.id,
            title="điểm race tag",
            pattern="〜たい",
            usage="muốn",
            examples=[],
            **fields,
        )
    )


def test_create_grammar_tag_race_retries_once():
    w = seed_basic()
    calls = _race_extras(w)
    point = _create(w, tags=["mong muốn"])
    assert calls["n"] == 2
    assert point.tags == ["mong muốn"]
    rows = run(
        w.catalog.list_grammar_in_lesson(w.lesson_a1_l1.id, limit=100)
    )
    assert [r.id for r in rows if r.title == "điểm race tag"] == [
        point.id
    ]


def test_update_grammar_source_race_retries_once():
    w = seed_basic()
    point = _create(w, tags=["gốc"])
    calls = _race_extras(w, "uq_grammar_sources_title", remove_point=False)
    updated = run(
        w.catalog.update_grammar_point(
            point.id,
            title="điểm race nguồn",
            source_title="Marugoto A1",
        )
    )
    assert calls["n"] == 2
    assert updated.title == "điểm race nguồn"
    assert updated.source_title == "Marugoto A1"


def test_grammar_extras_persistent_integrity_reraises():
    w = seed_basic()
    calls = _race_extras(w, always=True)
    with pytest.raises(IntegrityError):
        _create(w, tags=["mong muốn"])
    assert calls["n"] == 2
