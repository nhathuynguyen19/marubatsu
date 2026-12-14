"""Kẹp biên body Admin nội dung (ngữ pháp / kiến thức nền) theo cột DB.

Tiếp nối #734/#735/#739: schema In của Admin tạo/sửa điểm ngữ pháp và
kiến thức nền còn trần — chuỗi dài hơn cột String (title 250, pattern
500, url 2048, topic/group_name 100, slug 120) đi thẳng xuống Postgres
thành lỗi cột 500 thay vì 422; Text/JSONB/list không trần nhận payload
khổng lồ. Biên hợp lệ thật (đúng trần cột, nội dung dài hợp lý) vẫn qua.
"""

from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas import (
    FoundationIn,
    FoundationUpdateIn,
    GrammarExampleIn,
    GrammarPointIn,
    GrammarPointPatch,
)


def _grammar(**over):
    body = {
        "lesson_id": uuid4(),
        "title": "〜て ください",
        "pattern": "V-て + ください",
        "usage": "Nhờ ai làm gì lịch sự.",
        "examples": [],
    }
    body.update(over)
    return GrammarPointIn(**body)


def test_grammar_string_fields_match_db_columns():
    with pytest.raises(ValidationError):
        _grammar(title="x" * 251)
    with pytest.raises(ValidationError):
        _grammar(pattern="x" * 501)
    with pytest.raises(ValidationError):
        _grammar(url="https://example.com/" + "x" * 2048)
    with pytest.raises(ValidationError):
        _grammar(canonical_point_id="x" * 39)
    with pytest.raises(ValidationError):
        _grammar(source_title="x" * 251)
    with pytest.raises(ValidationError):
        _grammar(source_url="https://example.com/" + "x" * 2048)
    # Đúng trần cột vẫn qua.
    ok = _grammar(title="x" * 250, pattern="x" * 500, canonical_point_id="x" * 38)
    assert len(ok.title) == 250


def test_grammar_text_and_lists_bounded():
    with pytest.raises(ValidationError):
        _grammar(usage="x" * 20001)
    with pytest.raises(ValidationError):
        _grammar(tags=["t"] * 51)
    with pytest.raises(ValidationError):
        _grammar(tags=["x" * 101])
    with pytest.raises(ValidationError):
        _grammar(relation_ids=["x" * 39])
    with pytest.raises(ValidationError):
        _grammar(relation_ids=["a"] * 101)
    with pytest.raises(ValidationError):
        _grammar(foundation_ids=[uuid4()] * 101)
    with pytest.raises(ValidationError):
        _grammar(examples_list=[{"sentence_jp": "あ"}] * 101)
    with pytest.raises(ValidationError):
        _grammar(sort_order=100001)
    with pytest.raises(ValidationError):
        GrammarExampleIn(sentence_jp="x" * 2001)
    # Nội dung dài hợp lý + danh sách vừa vẫn qua.
    ok = _grammar(
        usage="x" * 20000,
        tags=["ngữ pháp"] * 50,
        examples_list=[{"sentence_jp": "水を ください。"}] * 100,
    )
    assert len(ok.examples_list) == 100


def test_grammar_examples_json_bounded():
    with pytest.raises(ValidationError):
        _grammar(examples=[{"jp": "x" * 2000}] * 100)
    with pytest.raises(ValidationError):
        GrammarPointPatch(examples="x" * 100001)
    assert _grammar(examples=[{"jp": "水を ください。"}]).examples


def test_foundation_fields_match_db_columns():
    with pytest.raises(ValidationError):
        FoundationIn(topic="x" * 101, content="nội dung")
    with pytest.raises(ValidationError):
        FoundationIn(topic="Chủ đề", content="x" * 50001)
    with pytest.raises(ValidationError):
        FoundationIn(topic="Chủ đề", content="nội dung", group_name="x" * 101)
    with pytest.raises(ValidationError):
        FoundationIn(topic="Chủ đề", content="nội dung", slug="x" * 121)
    with pytest.raises(ValidationError):
        FoundationIn(topic="Chủ đề", content="nội dung", tags=["x" * 101])
    with pytest.raises(ValidationError):
        FoundationUpdateIn(sort_order=-100001)
    ok = FoundationIn(
        topic="x" * 100, content="x" * 50000, slug="x" * 120, level="A2"
    )
    assert ok.level == "A2"
