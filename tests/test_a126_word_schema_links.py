"""A126 additive schema: POS check, API fields, kanji auto-stub sync."""
import asyncio
import uuid

from app.models import Kanji, Word, WordCharacter, WordKanji, WrittenCharacter
from app.schemas import WordOut
from app.services.word_links import PARTS_OF_SPEECH, sync_word_links
from tests.fakes import FakeSession, FakeStore


def run(coro):
    return asyncio.run(coro)


def test_word_out_exposes_dictionary_pos_aliases():
    out = WordOut(
        id=uuid.uuid4(), lesson_id=uuid.uuid4(),
        written_form="食べる", reading="たべる", meaning="ăn",
        dictionary_form="食べる", dictionary_reading="たべる",
        part_of_speech="verb-2", aliases="食べたい/食べない")
    assert out.part_of_speech == "verb-2"
    assert out.aliases == "食べたい/食べない"
    assert "verb-1" in PARTS_OF_SPEECH and len(PARTS_OF_SPEECH) == 17


def test_sync_creates_empty_kanji_stub_and_dedupes_links():
    store = FakeStore()
    session = FakeSession(store)
    word = Word(id=uuid.uuid4(), lesson_id=uuid.uuid4(),
                written_form="百々", reading="ひゃく",
                meaning="trăm")
    store.table(Word)[word.id] = word
    run(sync_word_links(session, word))
    kanji = list(store.table(Kanji).values())
    assert {k.character for k in kanji} == {"百", "々"}
    assert all(k.on_reading is None and k.kun_reading is None
               and k.meaning is None for k in kanji)
    assert len(store.table(WordCharacter)) == 2
    assert len(store.table(WordKanji)) == 2
    assert {c.character_type
            for c in store.table(WrittenCharacter).values()} == {"kanji"}
    # Exact sequence: edit written form, resync replaces links,
    # existing kanji rows remain (never deleted).
    word.written_form = "百円"
    run(sync_word_links(session, word))
    assert {k.character for k in store.table(Kanji).values()} == {
        "百", "々", "円"}
    assert len(store.table(WordCharacter)) == 2
