"""Admin ngữ pháp trỏ canonical/relation/foundation đã xóa hẳn.

Exact-sequence: Admin còn cache id cũ, tạo/sửa điểm ngữ pháp kèm
liên kết ghost. Trước sửa service ghi thẳng xuống FK Postgres ->
IntegrityError/500; sau sửa phải lỗi nghiệp vụ đọc được trước mọi
mutation, point/link cũ giữ nguyên. Dòng còn kể cả xóa mềm vẫn thỏa
FK nên giữ hành vi cũ.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.services.errors import NotFoundError
from tests.world import run, seed_basic


def _create(w, title, **fields):
    return run(
        w.catalog.create_grammar_point(
            lesson_id=w.lesson_a1_l1.id,
            title=title,
            pattern=title,
            usage="dùng",
            examples=[],
            **fields,
        )
    )


def _grammar_count(w):
    return len(
        run(
            w.grammar_points.list(
                limit=100,
                include_deleted=True,
                include_inactive=True,
            )
        )
    )


def test_create_grammar_ghost_canonical_rejected_before_insert():
    w = seed_basic()
    before = _grammar_count(w)

    with pytest.raises(NotFoundError) as exc:
        _create(w, "ghost canonical", canonical_point_id="g-da-xoa-han")

    assert exc.value.reason == "grammar_canonical_not_found"
    assert _grammar_count(w) == before


def test_create_grammar_ghost_relation_rejected_before_insert():
    w = seed_basic()
    other = _create(w, "điểm liên quan")
    before = _grammar_count(w)

    with pytest.raises(NotFoundError) as exc:
        _create(
            w,
            "ghost relation",
            relation_ids=[other.id, "g-da-xoa-han"],
        )

    assert exc.value.reason == "grammar_relation_not_found"
    assert _grammar_count(w) == before


def test_update_grammar_ghost_foundation_preserves_point_and_links():
    w = seed_basic()
    point = _create(w, "điểm chính")
    other = _create(w, "điểm liên quan")
    foundation = run(
        w.catalog.create_foundation(
            is_admin=True,
            topic="Kiến thức nền",
            content="Nội dung",
        )
    )
    run(
        w.catalog.update_grammar_point(
            point.id,
            relation_ids=[other.id],
            foundation_ids=[foundation.id],
        )
    )

    with pytest.raises(NotFoundError) as exc:
        run(
            w.catalog.update_grammar_point(
                point.id,
                title="không được ghi",
                relation_ids=[],
                foundation_ids=[foundation.id, uuid4()],
            )
        )

    assert exc.value.reason == "grammar_foundation_not_found"
    saved = run(
        w.grammar_points.get_by_id(
            point.id, include_deleted=True, include_inactive=True
        )
    )
    assert saved.title == "điểm chính"
    assert saved.relation_ids == [other.id]
    assert saved.foundation_ids == [foundation.id]


def test_soft_deleted_grammar_targets_still_satisfy_fk():
    w = seed_basic()
    canonical = _create(w, "điểm chuẩn")
    relation = _create(w, "điểm liên quan")
    foundation = run(
        w.catalog.create_foundation(
            is_admin=True,
            topic="Kiến thức nền",
            content="Nội dung",
        )
    )
    run(w.catalog.delete_grammar_point(canonical.id))
    run(w.catalog.delete_grammar_point(relation.id))
    run(
        w.catalog.delete_foundation(
            foundation_id=foundation.id, is_admin=True
        )
    )

    point = _create(
        w,
        "liên kết dòng xóa mềm",
        canonical_point_id=canonical.id,
        relation_ids=[relation.id],
        foundation_ids=[foundation.id],
    )

    assert point.canonical_point_id == canonical.id
    assert point.relation_ids == [relation.id]
    assert point.foundation_ids == [foundation.id]
