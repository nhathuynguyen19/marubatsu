"""Tra ky tu viet phai strip + chuan hoa NFC khoa tra cuu.

written_characters.character unique luu dang NFC (seed), moi duong
ghi cap tu deu strip + NFC (#811/#812), nhung
GET /catalog/characters/{character} -> CatalogService.get_character
truyen nguyen van xuong get_by_character: truy van thua khoang trang
hai dau hoac dang NFD (ga = ka + dakuten ket hop) tra 404 du ky tu
dang NFC ton tai.
"""
from __future__ import annotations

import unicodedata

from tests.world import run, seed_basic

# ga NFC (U+304C) va NFD (ka U+304B + dakuten ket hop U+3099).
GA_NFC = "が"
GA_NFD = "が"
# pa NFC (U+3071) va NFD (ha U+306F + handakuten U+309A).
PA_NFC = "ぱ"
PA_NFD = "ぱ"


def _seed():
    w = seed_basic()
    w.c_ga = w.character(GA_NFC, "hiragana")
    w.c_pa = w.character(PA_NFC, "hiragana")
    return w


def test_character_nfd_query_finds_nfc_row():
    assert unicodedata.normalize("NFC", GA_NFD) == GA_NFC
    assert unicodedata.normalize("NFC", PA_NFD) == PA_NFC
    w = _seed()
    found = run(w.catalog.get_character(GA_NFD))
    assert found is not None and found.id == w.c_ga.id
    found = run(w.catalog.get_character(PA_NFD))
    assert found is not None and found.id == w.c_pa.id


def test_character_whitespace_query_finds_row():
    w = _seed()
    found = run(w.catalog.get_character(f" {GA_NFC} "))
    assert found is not None and found.id == w.c_ga.id
    found = run(w.catalog.get_character(f"\t{PA_NFC}\n"))
    assert found is not None and found.id == w.c_pa.id
    # Khoang trang toan chieu U+3000 hai dau cung cat nhu strip thuong.
    found = run(w.catalog.get_character(f"\u3000{GA_NFC}\u3000"))
    assert found is not None and found.id == w.c_ga.id


def test_character_exact_and_inner_space_unchanged():
    w = _seed()
    found = run(w.catalog.get_character(GA_NFC))
    assert found is not None and found.id == w.c_ga.id
    # Khoang trang ben trong giu nguyen: khong khop ky tu khong co no.
    assert run(w.catalog.get_character("か き")) is None
    assert run(w.catalog.get_character("か")) is None
    assert run(w.catalog.get_character("   ")) is None
