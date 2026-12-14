"""Khóa danh mục bảng trong đặc tả PTTKHTTT/UML khớp model thật."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_pttkhttt_database_catalog_matches_models() -> None:
    tables: set[str] = set()
    for path in sorted((ROOT / "app" / "models").glob("*.py")):
        tables |= set(
            re.findall(r'__tablename__\s*=\s*"([^"]+)"', path.read_text(encoding="utf-8"))
        )

    document = (ROOT / "docs" / "pttkhttt-uml" / "03-database.md").read_text(
        encoding="utf-8"
    )
    missing = sorted(table for table in tables if f"`{table}`" not in document and table not in document)
    assert not missing, f"bảng thiếu trong tài liệu database: {missing}"
    assert f"**{len(tables)} bảng**" in document

    # Các cột/quan hệ dễ trôi khỏi đặc tả khi migration mới vào dev.
    for marker in (
        "username UK",
        "ranking_public",
        "group_name",
        "current_course_id FK",
        "current_lesson_id FK",
        "grammar_course_id FK",
        "grammar_lesson_id FK",
        "sidebar_is_collapsed",
        "uuid user_id PK,FK",
        "string scope_key PK",
    ):
        assert marker in document, f"thiếu dấu mốc {marker} trong tài liệu database"
