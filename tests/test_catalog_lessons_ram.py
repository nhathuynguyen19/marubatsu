"""Test GET /catalog/lessons phục vụ từ RAM — parity với đường DB.

Frontend mergeDelta gọi endpoint này khi version nhóm lessons đổi
để nạp lại cả nhóm (trước đây 404, bài xóa cứng không bị loại khỏi
cache client). Khóa parity: cùng tập bài công khai, cùng thứ tự
khóa chính, cùng phân trang, cùng loại nháp/xóa mềm/tắt.
"""

from __future__ import annotations

import uuid

from app.models import Lesson
from tests.test_catalog_cache import _seed_rich
from tests.test_catalog_per_lesson_ram import _catalog_with_cache
from tests.world import run


def _ids(service, offset=0, limit=1000):
    return [
        lesson.id
        for lesson in run(
            service.list_all_lessons(offset=offset, limit=limit)
        )
    ]


def _extra_lesson(w, name, **flags):
    lesson = Lesson(
        id=uuid.uuid4(),
        course_id=w.course_a1_1.id,
        name=name,
        lesson_number=99,
        book_type="Katsudoo",
        **flags,
    )
    w.put(lesson)
    return lesson


def test_ram_list_all_lessons_equals_db():
    w, _ = _seed_rich()
    _, catalog_ram = _catalog_with_cache(w)
    assert _ids(catalog_ram) == _ids(w.catalog)
    assert len(_ids(catalog_ram)) == 4


def test_ram_list_all_lessons_pagination_equals_db():
    w, _ = _seed_rich()
    _, catalog_ram = _catalog_with_cache(w)
    for offset, limit in [(0, 1), (1, 2), (3, 10), (5, 10)]:
        assert _ids(catalog_ram, offset, limit) == _ids(
            w.catalog, offset, limit
        )


def test_ram_list_all_lessons_excludes_draft_deleted_inactive():
    w, _ = _seed_rich()
    draft = _extra_lesson(w, "Bài nháp", is_public=False)
    deleted = _extra_lesson(w, "Bài xóa mềm", is_deleted=True)
    inactive = _extra_lesson(w, "Bài tắt", is_activated=False)
    _, catalog_ram = _catalog_with_cache(w)
    ram_ids = _ids(catalog_ram)
    assert ram_ids == _ids(w.catalog)
    for excluded in (draft, deleted, inactive):
        assert excluded.id not in ram_ids
