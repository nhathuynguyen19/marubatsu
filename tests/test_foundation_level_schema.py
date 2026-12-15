"""Schema level kiến thức nền chưa strip/upper như service.

Exact-sequence: Admin tạo foundation qua FoundationIn level " a1 "
rồi sửa qua FoundationUpdateIn level "\\ta2\\n", đưa model_dump vào
service như router. Service _clean_foundation_fields strip + upper
(a1 -> A1, toàn khoảng trắng -> None) và lọc đọc đã strip + upper
ở #823, nhưng schema Literal["A1", "A2"] chặn 422 trước khi tới
service. Sau sửa validator strip + upper, trống -> None; khoảng
trắng bên trong, fullwidth, zero-width và sai thật vẫn lỗi.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas import FoundationIn, FoundationUpdateIn
from tests.world import run, seed_basic


def test_create_and_update_level_strip_upper_like_service():
    w = seed_basic()
    body = FoundationIn(
        topic="mức a1", content="nội dung", level=" a1 "
    )
    assert body.level == "A1"
    row = run(
        w.catalog.create_foundation(is_admin=True, **body.model_dump())
    )
    assert row.level == "A1"

    patch = FoundationUpdateIn(level="\ta2\n")
    assert patch.level == "A2"
    row = run(
        w.catalog.update_foundation(
            foundation_id=row.id,
            is_admin=True,
            **patch.model_dump(exclude_unset=True),
        )
    )
    assert row.level == "A2"
    assert (
        FoundationIn(
            topic="x", content="y", level="\u00a0a1\u3000"
        ).level
        == "A1"
    )


def test_blank_level_means_none_like_service():
    assert FoundationIn(topic="x", content="y", level="").level is None
    assert (
        FoundationIn(topic="x", content="y", level="  \t\n ").level
        is None
    )
    assert FoundationUpdateIn(level="   ").level is None
    assert FoundationUpdateIn(level=None).level is None
    assert FoundationIn(topic="x", content="y").level is None


def test_inner_space_fullwidth_and_invalid_still_rejected():
    for bad in ("A 1", "Ａ１", "ａ２", "A\u200b1", "\u200bA1", "B1", "A3"):
        with pytest.raises(ValidationError):
            FoundationIn(topic="x", content="y", level=bad)
        with pytest.raises(ValidationError):
            FoundationUpdateIn(level=bad)
    assert FoundationIn(topic="x", content="y", level="A1").level == "A1"
