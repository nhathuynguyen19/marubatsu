"""Test RAM nét bài: lesson_characters từ cache không query DB."""

from __future__ import annotations

import asyncio
import uuid

from app.models import WrittenCharacter
from app.services.catalog_cache import CatalogCache
from tests.world import seed_basic


def run(coro):
    return asyncio.run(coro)


def test_lesson_characters_ram():
    w = seed_basic()
    cache = CatalogCache()
    cache.lessons = {w.lesson_a1_l1.id: w.lesson_a1_l1}
    cache.occurrences = {w.occ_origin.id: w.occ_origin}
    char = WrittenCharacter(
        id=uuid.uuid4(),
        character="あ",
        character_type="hiragana",
        stroke_data={"p": ["M1"], "m": [[1, 2]]},
    )
    cache.written_characters = {char.id: char}
    cache.characters_by_word = {w.w_akarui.id: [(0, char.id)]}
    rows = cache.lesson_characters(w.lesson_a1_l1.id)
    assert [r.character for r in rows] == ["あ"]
    assert rows[0].stroke_data["p"] == ["M1"]
    assert cache.lesson_characters(uuid.uuid4()) is None
