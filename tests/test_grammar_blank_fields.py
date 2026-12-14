"""Admin ngữ pháp title/pattern/usage trống hoặc toàn khoảng trắng.

Exact-sequence: tạo điểm với title/pattern/usage rỗng, sửa điểm
đang tốt thành title toàn khoảng trắng. Schema chỉ kẹp trần độ
dài, service chưa kiểm trống như foundation/word nên điểm trắng
lọt vào catalog. Sau sửa phải lỗi nghiệp vụ đọc được trước
mutation, dữ liệu cũ giữ nguyên; giá trị có nội dung được cắt
khoảng trắng hai đầu như các trường phụ.
"""

from __future__ import annotations

import pytest

from app.services.errors import ValidationError
from tests.world import run, seed_basic


def _create(w, **fields):
    base = {
        "lesson_id": w.lesson_a1_l1.id,
        "title": "điểm chính",
        "pattern": "〜です",
        "usage": "dùng",
        "examples": [],
    }
    base.update(fields)
    return run(w.catalog.create_grammar_point(**base))


def _saved(w, point_id):
    return run(
        w.grammar_points.get_by_id(
            point_id, include_deleted=True, include_inactive=True
        )
    )


@pytest.mark.parametrize(
    "field", ["title", "pattern", "usage"]
)
def test_create_grammar_blank_core_field_rejected(field):
    w = seed_basic()

    with pytest.raises(ValidationError) as exc:
        _create(w, **{field: "   "})

    assert exc.value.reason == "grammar_field_empty"
    points = run(w.catalog.list_grammar_in_lesson(w.lesson_a1_l1.id))
    assert all(p.title.strip() for p in points)


def test_update_grammar_blank_title_rejected_keeps_old():
    w = seed_basic()
    point = _create(w)

    with pytest.raises(ValidationError) as exc:
        run(
            w.catalog.update_grammar_point(
                point.id, title="  ", pattern="〜ます"
            )
        )

    assert exc.value.reason == "grammar_field_empty"
    saved = _saved(w, point.id)
    assert saved.title == "điểm chính"
    assert saved.pattern == "〜です"


def test_grammar_core_fields_stripped_and_partial_update_ok():
    w = seed_basic()
    point = _create(
        w, title="  điểm chính  ", pattern=" 〜です ", usage=" dùng "
    )
    assert point.title == "điểm chính"
    assert point.pattern == "〜です"
    assert point.usage == "dùng"

    run(
        w.catalog.update_grammar_point(
            point.id, meaning_vi="nghĩa mới"
        )
    )
    saved = _saved(w, point.id)
    assert saved.title == "điểm chính"
    assert saved.meaning_vi == "nghĩa mới"
