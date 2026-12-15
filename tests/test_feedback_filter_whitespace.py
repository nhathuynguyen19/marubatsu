"""Loc feedback Admin chua strip.

Duong tao strip page/context_type/context_id ve None, status/type
canonical chu thuong, nhung list_all so nguyen van: status=" new "
bi ValidationError, page/context thua khoang trang hai dau tra rong
du dong ton tai, loc toan khoang trang khong coi nhu khong loc.
Chuan hoa: strip, trong -> khong loc; khoang trang ben trong giu
nguyen (khong khop), status/type sai that van ValidationError.
"""

from __future__ import annotations

import pytest

from app.services.errors import ValidationError
from tests.world import run, seed_basic


def _seed(w):
    row = run(
        w.feedback_svc.create_feedback(
            None, type="bug", content="lỗi học",
            page="/study", context_type="study_word",
            context_id="AbC 123",
        )
    )
    other = run(
        w.feedback_svc.create_feedback(
            None, type="suggestion", content="góp ý",
            page="/lookup",
        )
    )
    return row, other


def test_filter_padded_status_type_page_context_matches():
    w = seed_basic()
    row, _other = _seed(w)
    rows = run(
        w.feedback_svc.list_all(
            status="  new\t", type="\nbug ",
            page=" /study ", context_type=" study_word",
            context_id="AbC 123  ",
        )
    )
    assert [r.id for r in rows] == [row.id]


def test_filter_whitespace_only_means_no_filter():
    w = seed_basic()
    row, other = _seed(w)
    rows = run(
        w.feedback_svc.list_all(
            status="   ", type="\t\n", page=" ",
            context_type="  ", context_id="\u3000",
        )
    )
    assert {r.id for r in rows} == {row.id, other.id}


def test_filter_inner_space_and_invalid_still_no_match():
    w = seed_basic()
    _seed(w)
    # Khoảng trắng bên trong giữ nguyên: không khớp context_id thật.
    rows = run(w.feedback_svc.list_all(context_id="AbC  123"))
    assert rows == []
    # Hoa thường context giữ nguyên (chỉ strip, không lower).
    rows = run(w.feedback_svc.list_all(context_id="abc 123"))
    assert rows == []
    # Status/type sai thật vẫn lỗi, không lặng lẽ bỏ lọc.
    with pytest.raises(ValidationError):
        run(w.feedback_svc.list_all(status=" pending "))
    with pytest.raises(ValidationError):
        run(w.feedback_svc.list_all(type=" Bug "))
