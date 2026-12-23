"""A126: sync word character/kanji links, auto-create kanji stubs.

Missing kanji get empty stubs (on/kun/meaning/Han-Viet NULL, shown as
"chua co du lieu"); readings are never invented. Kanji rows are never
deleted here, including orphans after a word edit.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Kanji, Word, WordCharacter, WordKanji, WrittenCharacter

PARTS_OF_SPEECH = (
    "noun", "verb-1", "verb-2", "verb-3", "i-adj", "na-adj",
    "adverb", "pronoun", "counter", "name", "expression",
    "interjection", "suffix", "prefix", "particle", "conjunction",
    "other",
)


def _char_type(char: str) -> str | None:
    if "\u3040" <= char <= "\u309f":
        return "hiragana"
    if "\u30a0" <= char <= "\u30ff":
        return "katakana"
    if char == "\u3005" or "\u3400" <= char <= "\u9fff":
        return "kanji"
    return None


async def sync_word_links(session: AsyncSession, word: Word) -> None:
    await session.execute(
        delete(WordCharacter).where(WordCharacter.word_id == word.id))
    await session.execute(
        delete(WordKanji).where(WordKanji.word_id == word.id))
    await session.flush()
    now = word.edited_at or datetime.now(timezone.utc)
    seen_kanji: set[uuid.UUID] = set()
    for position, char in enumerate(word.written_form or ""):
        ctype = _char_type(char)
        if ctype is None:
            continue
        written = await session.scalar(select(WrittenCharacter).where(
            WrittenCharacter.character == char))
        if written is None:
            written = WrittenCharacter(
                id=uuid.uuid4(), character=char, character_type=ctype,
                stroke_data={}, is_deleted=False, is_public=True,
                edited_at=now)
            session.add(written)
            await session.flush()
        session.add(WordCharacter(
            word_id=word.id, character_id=written.id,
            position_in_word=position))
        if ctype != "kanji":
            continue
        kanji = await session.scalar(select(Kanji).where(
            Kanji.character == char))
        if kanji is None:
            kanji = Kanji(
                id=uuid.uuid4(), character=char, stroke_data={},
                on_reading=None, kun_reading=None, meaning=None,
                han_viet=None, han_viet_meaning=None,
                is_deleted=False, is_public=True, edited_at=now)
            session.add(kanji)
            await session.flush()
        if kanji.id not in seen_kanji:
            seen_kanji.add(kanji.id)
            session.add(WordKanji(word_id=word.id, kanji_id=kanji.id))
    await session.flush()
