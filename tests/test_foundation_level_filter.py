"""Lọc level kiến thức nền chưa strip.

Exact-sequence: Admin tạo foundation level " a1 " (đường ghi strip +
upper canonical A1) và một foundation A2; rồi lọc list_foundations
bằng level thừa khoảng trắng/chữ thường/toàn khoảng trắng. Trước
sửa đường đọc chỉ upper chưa strip nên " a1 " trả rỗng dù dòng A1
tồn tại, level toàn khoảng trắng lọc rỗng thay vì coi như không
lọc như q/tag/group_name. Sau sửa strip + upper, trống → không
lọc; khoảng trắng bên trong và fullwidth giữ nguyên (không khớp).
"""

from __future__ import annotations

from tests.world import run, seed_basic


def _create(w, topic, level):
    return run(
        w.catalog.create_foundation(
            is_admin=True, topic=topic, content="nội dung", level=level
        )
    )


def _topics(w, level):
    items, total = run(w.catalog.list_foundations(level=level))
    return sorted(row.topic for row in items), total


def test_level_filter_strips_and_uppers_like_write_side():
    w = seed_basic()
    a1 = _create(w, "mức a1", " a1 ")
    _create(w, "mức a2", "A2")
    assert a1.level == "A1"

    assert _topics(w, " a1 ") == (["mức a1"], 1)
    assert _topics(w, "\tA2\n") == (["mức a2"], 1)
    assert _topics(w, "\u00a0a2\u3000") == (["mức a2"], 1)


def test_level_filter_blank_means_no_filter():
    w = seed_basic()
    _create(w, "mức a1", "A1")
    _create(w, "mức a2", "A2")

    topics, total = _topics(w, "   ")
    assert total == 2
    assert topics == ["mức a1", "mức a2"]


def test_level_filter_inner_space_and_fullwidth_do_not_match():
    w = seed_basic()
    _create(w, "mức a1", "A1")

    assert _topics(w, "A 1") == ([], 0)
    assert _topics(w, "Ａ１") == ([], 0)
    assert _topics(w, "A1") == (["mức a1"], 1)
