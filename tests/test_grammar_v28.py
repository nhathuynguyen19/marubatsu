"""Test V28 Ngữ pháp: cột mới, ví dụ/nhãn/liên kết, list nhẹ, tìm/lọc.

Không import app.main. Service qua World/fakes; migration kiểm tĩnh.
"""

from __future__ import annotations

import pathlib

from app.schemas import GrammarPointListOut, GrammarPointOut
from scripts.seed_grammar import _example_rows
from tests.world import run, seed_basic


def test_migration_v28_chain_and_backfill():
    text = pathlib.Path(
        "alembic/versions/"
        "b28c9d0e1f2a_v28_grammar_meaning_formula_tags.py"
    ).read_text()
    assert 'revision = "b28c9d0e1f2a"' in text
    assert 'down_revision = "a27b8c9d0e1f"' in text
    for name in (
        "meaning_vi", "formula", "notes", "sort_order",
        "search_keywords", "source_id", "grammar_sources",
        "grammar_examples", "grammar_tags", "grammar_point_tags",
        "grammar_point_relations",
    ):
        assert name in text
    # Giữ JSONB cũ cho rollback, không tạo bảng nền trùng.
    assert "drop_column(\"grammar_points\", \"examples\")" not in text
    assert "grammar_point_foundations" not in text.split(
        "def upgrade"
    )[1]


def test_seed_example_rows_string_and_dict():
    class P:
        examples = [
            "私は学生です。",
            {"japanese": "本を読みます。", "reading": "ほんをよみます",
             "meaning": "Tôi đọc sách."},
            "",
        ]

    rows = _example_rows(P())
    assert len(rows) == 2
    assert rows[0]["sentence_jp"] == "私は学生です。"
    assert rows[1]["meaning_vi"] == "Tôi đọc sách."
    assert [r["sort_order"] for r in rows] == [0, 1]


def test_create_update_grammar_v28_extras_and_search():
    w = seed_basic()
    lesson = w.lesson_a1_l1
    point = run(
        w.catalog.create_grammar_point(
            lesson_id=lesson.id,
            title="V-てください",
            pattern="V-て + ください",
            usage="yêu cầu lịch sự",
            examples=["ドアを開けてください。"],
            meaning_vi="hãy làm ơn",
            formula="V-て + ください",
            notes="không dùng cho mệnh lệnh cứng",
            sort_order=3,
            search_keywords="te kudasai hay lam on",
            source_title="Marugoto A1",
            source_url="https://example.invalid/marugoto",
            tags=["yêu cầu", "V-て"],
            examples_list=[{
                "sentence_jp": "ドアを開けてください。",
                "reading": "ドアをあけてください",
                "meaning_vi": "Hãy mở cửa.",
                "sort_order": 0,
            }],
        )
    )
    assert point.meaning_vi == "hãy làm ơn"
    assert point.tags == ["V-て", "yêu cầu"]
    assert point.examples_list[0]["meaning_vi"] == "Hãy mở cửa."
    assert point.source_title == "Marugoto A1"
    out = GrammarPointOut.model_validate(point)
    assert out.formula == "V-て + ください"
    light = GrammarPointListOut.model_validate(point)
    assert light.meaning_vi == "hãy làm ơn"
    assert not hasattr(light, "usage")

    # Tìm theo nghĩa/từ khóa/ví dụ + lọc nhãn.
    for q in ("hãy làm ơn", "kudasai", "ドアを"):
        found = run(w.catalog.list_grammar_by_course(query=q))
        assert point.id in [p.id for p in found], q
    found = run(w.catalog.list_grammar_by_course(tag="yêu cầu"))
    assert [p.id for p in found] == [point.id]

    # Regression route light 12/12: GET ?light=true từng 500 vì
    # response_model GrammarPointOut validate thẻ nhẹ thiếu
    # usage/examples. Route phải trả 200 thẻ nhẹ + 200 bản đầy đủ.
    from fastapi.testclient import TestClient

    from app.main import app
    from app.routers import deps as deps_mod

    app.dependency_overrides[deps_mod.get_catalog_service] = (
        lambda: w.catalog
    )
    try:
        with TestClient(app, raise_server_exceptions=False) as c:
            r = c.get("/catalog/grammar", params={"light": "true"})
            assert r.status_code == 200, r.text
            light_rows = [x for x in r.json() if x["id"] == point.id]
            assert len(light_rows) == 1
            assert light_rows[0]["meaning_vi"] == "hãy làm ơn"
            assert "usage" not in light_rows[0]
            assert "examples" not in light_rows[0]
            r_full = c.get("/catalog/grammar")
            assert r_full.status_code == 200, r_full.text
            full_rows = [
                x for x in r_full.json() if x["id"] == point.id
            ]
            assert full_rows[0]["usage"] == "yêu cầu lịch sự"
    finally:
        app.dependency_overrides.clear()

    # Sửa đủ trường + liên quan/Kiến thức nền.
    other = run(
        w.catalog.create_grammar_point(
            lesson_id=lesson.id, title="V-ないでください",
            pattern="V-ないで + ください", usage="đừng",
            examples=[],
        )
    )
    foundation = run(
        w.catalog.create_foundation(
            is_admin=True,
            topic="Kiến thức nền V28",
            content="Nội dung nền",
        )
    )
    foundation_id = foundation.id
    updated = run(
        w.catalog.update_grammar_point(
            point.id,
            meaning_vi="hãy (lịch sự)",
            relation_ids=[other.id, point.id],
            foundation_ids=[foundation_id],
        )
    )
    assert updated.meaning_vi == "hãy (lịch sự)"
    assert updated.relation_ids == [other.id]
    assert updated.foundation_ids == [foundation_id]
