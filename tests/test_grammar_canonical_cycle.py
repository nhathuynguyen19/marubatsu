"""Admin ngữ pháp canonical tự trỏ / vòng lặp.

Exact-sequence: sửa điểm A đặt canonical = A, hoặc A->B rồi sửa B
đặt canonical = A. #795 chỉ kiểm tồn tại nên vòng lọt; điểm chuẩn
không còn là gốc. Sau sửa phải lỗi nghiệp vụ đọc được trước
mutation, dữ liệu cũ giữ nguyên. Chuỗi thẳng A->B->C và canonical
xóa mềm vẫn hợp lệ.
"""

from __future__ import annotations

import pytest

from app.services.errors import ValidationError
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


def _saved(w, point_id):
    return run(
        w.grammar_points.get_by_id(
            point_id, include_deleted=True, include_inactive=True
        )
    )


def test_update_grammar_canonical_self_reference_rejected():
    w = seed_basic()
    point = _create(w, "điểm chính")

    with pytest.raises(ValidationError) as exc:
        run(
            w.catalog.update_grammar_point(
                point.id,
                title="không được ghi",
                canonical_point_id=point.id,
            )
        )

    assert exc.value.reason == "grammar_canonical_cycle"
    saved = _saved(w, point.id)
    assert saved.title == "điểm chính"
    assert saved.canonical_point_id is None


def test_update_grammar_canonical_two_node_cycle_rejected():
    w = seed_basic()
    root = _create(w, "điểm gốc")
    child = _create(w, "điểm con", canonical_point_id=root.id)

    with pytest.raises(ValidationError) as exc:
        run(
            w.catalog.update_grammar_point(
                root.id, canonical_point_id=child.id
            )
        )

    assert exc.value.reason == "grammar_canonical_cycle"
    assert _saved(w, root.id).canonical_point_id is None
    assert _saved(w, child.id).canonical_point_id == root.id


def test_update_grammar_canonical_long_cycle_rejected():
    w = seed_basic()
    a = _create(w, "điểm A")
    b = _create(w, "điểm B", canonical_point_id=a.id)
    c = _create(w, "điểm C", canonical_point_id=b.id)

    with pytest.raises(ValidationError) as exc:
        run(
            w.catalog.update_grammar_point(
                a.id, canonical_point_id=c.id
            )
        )

    assert exc.value.reason == "grammar_canonical_cycle"
    assert _saved(w, a.id).canonical_point_id is None


def test_straight_canonical_chain_and_soft_deleted_root_ok():
    w = seed_basic()
    root = _create(w, "điểm gốc")
    mid = _create(w, "điểm giữa", canonical_point_id=root.id)
    leaf = _create(w, "điểm lá")
    run(
        w.catalog.update_grammar_point(
            leaf.id, canonical_point_id=mid.id
        )
    )
    assert _saved(w, leaf.id).canonical_point_id == mid.id

    run(w.catalog.delete_grammar_point(root.id))
    other = _create(
        w, "trỏ gốc xóa mềm", canonical_point_id=root.id
    )
    assert other.canonical_point_id == root.id
