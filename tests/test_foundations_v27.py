"""Test V27 Kiến thức nền: slug/summary/tags/level/sort_order/keywords.

Không import app.main. Seed data kiểm tĩnh; service qua World/fakes.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.schemas import FoundationListOut, FoundationOut
from app.services.errors import NotFoundError, ValidationError
from scripts.foundations_seed_data import FOUNDATION_SEED
from tests.world import run, seed_basic


def test_seed_15_groups_unique_slug_full_fields():
    assert len(FOUNDATION_SEED) == 15
    slugs = [x["slug"] for x in FOUNDATION_SEED]
    assert len(set(slugs)) == 15
    groups = [x["group_name"] for x in FOUNDATION_SEED]
    assert len(set(groups)) == 15
    for item in FOUNDATION_SEED:
        assert item["summary"]
        assert item["tags"]
        assert item["level"] in ("A1", "A2")
        assert item["search_keywords"]
        assert "|" in item["content"]  # Markdown có bảng
        assert "category" not in item  # bỏ category theo chốt Thư ký


def test_create_update_foundation_v27_fields_and_validation():
    w = seed_basic()
    row = run(
        w.catalog.create_foundation(
            is_admin=True,
            topic="Trợ từ",
            content="nội dung",
            group_name="Trợ từ",
            slug="Tro-Tu",
            summary="tóm tắt",
            tags=["Trợ Từ", "trợ từ", "particle"],
            level="a1",
            sort_order=4,
            search_keywords="tro tu particle",
        )
    )
    assert row.slug == "tro-tu"
    assert row.tags == ["trợ từ", "particle"]
    assert row.level == "A1"
    # Slug trùng bị chặn.
    with pytest.raises(ValidationError):
        run(
            w.catalog.create_foundation(
                is_admin=True,
                topic="Khác",
                content="x",
                slug="tro-tu",
            )
        )
    # Level sai / slug sai bị chặn.
    with pytest.raises(ValidationError):
        run(
            w.catalog.create_foundation(
                is_admin=True, topic="Khác", content="x", level="B1"
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.catalog.create_foundation(
                is_admin=True, topic="Khác", content="x", slug="có dấu"
            )
        )
    # Sửa đủ trường, edited_at đơn điệu tăng.
    before = row.edited_at
    row = run(
        w.catalog.update_foundation(
            foundation_id=row.id,
            is_admin=True,
            summary="tóm tắt mới",
            sort_order=9,
        )
    )
    assert row.summary == "tóm tắt mới"
    assert row.sort_order == 9
    assert row.edited_at >= before


def test_list_foundations_filter_search_sort_and_detail():
    w = seed_basic()
    a = run(
        w.catalog.create_foundation(
            is_admin=True,
            topic="Trợ từ",
            content="c1",
            group_name="Trợ từ",
            slug="tro-tu",
            summary="vai trò trợ từ",
            tags=["particle"],
            level="A1",
            sort_order=2,
            search_keywords="tro tu",
        )
    )
    run(
        w.catalog.create_foundation(
            is_admin=True,
            topic="Chia thể",
            content="c2",
            group_name="Chia thể động từ",
            slug="chia-the",
            tags=["futsuukei"],
            level="A2",
            sort_order=1,
            search_keywords="chia the",
        )
    )
    items, total = run(w.catalog.list_foundations(level="A1"))
    assert total == 1 and items[0].id == a.id
    items, total = run(w.catalog.list_foundations(tag="FUTSUUKEI"))
    assert total == 1 and items[0].slug == "chia-the"
    items, total = run(w.catalog.list_foundations(q="vai trò"))
    assert total == 1 and items[0].id == a.id
    items, total = run(
        w.catalog.list_foundations(group_name="Trợ từ")
    )
    assert total == 1
    detail = run(w.catalog.get_foundation(a.id))
    assert detail.content == "c1"
    with pytest.raises(NotFoundError):
        run(w.catalog.get_foundation(uuid4()))


def test_foundation_schemas_light_has_no_content():
    w = seed_basic()
    row = run(
        w.catalog.create_foundation(
            is_admin=True,
            topic="Trợ từ",
            content="nội dung dài",
            slug="tro-tu",
            summary="tóm tắt",
            tags=["particle"],
            level="A1",
            sort_order=4,
            search_keywords="tro tu particle",
        )
    )
    full = FoundationOut.model_validate(row)
    assert full.content == "nội dung dài"
    assert full.slug == "tro-tu"
    light = FoundationListOut.model_validate(row).model_dump()
    assert "content" not in light
    assert "example" not in light
    assert light["summary"] == "tóm tắt"
    # UI PR262 tìm phía client trên thẻ nhẹ nên list phải trả keywords.
    assert light["search_keywords"] == "tro tu particle"


def test_migration_single_head_v27_after_v26():
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(Config("alembic.ini"))
    heads = script.get_heads()
    # Migration sau V27 tiếp tục nối chuỗi nhưng toàn repo chỉ một head.
    assert len(heads) == 1
    assert "a27b8c9d0e1f" in {
        rev.revision for rev in script.walk_revisions()
    }
    rev = script.get_revision("a27b8c9d0e1f")
    assert rev.down_revision == "a7b8c9d0e1f2"
