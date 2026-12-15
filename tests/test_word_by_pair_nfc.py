"""Tra tu theo cap phai strip + chuan hoa NFC khoa tra cuu.

Moi duong ghi cap written_form/reading deu strip + NFC (words.py
tao/sua tu tu tao + Admin sua Kho, sync.py push custom), nhung
GET /words/by-pair -> CatalogService.find_word_by_pair truyen
nguyen van xuong get_by_pair: truy van thua khoang trang hai dau
hoac dang NFD (ga = ka + dau dakuten ket hop) tra 404 du tu Kho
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
    w.w_ga = w.word(w.lesson_a1_l1, GA_NFC, PA_NFC, "test")
    return w


def test_by_pair_nfd_query_finds_nfc_word():
    assert unicodedata.normalize("NFC", GA_NFD) == GA_NFC
    assert unicodedata.normalize("NFC", PA_NFD) == PA_NFC
    w = _seed()
    found = run(w.catalog.find_word_by_pair(GA_NFD, PA_NFD))
    assert found is not None and found.id == w.w_ga.id


def test_by_pair_whitespace_query_finds_word():
    w = _seed()
    found = run(w.catalog.find_word_by_pair(f" {GA_NFC} ", f"\t{PA_NFC}\n"))
    assert found is not None and found.id == w.w_ga.id
    found = run(w.catalog.find_word_by_pair(" あかるい ", "あかるい"))
    assert found is not None and found.id == w.w_akarui.id


def test_by_pair_exact_and_inner_space_unchanged():
    w = _seed()
    found = run(w.catalog.find_word_by_pair(GA_NFC, PA_NFC))
    assert found is not None and found.id == w.w_ga.id
    # Khoang trang ben trong giu nguyen: khong khop tu khong co no.
    assert run(w.catalog.find_word_by_pair("あ かるい", "あかるい")) is None
    assert run(w.catalog.find_word_by_pair("あかる", "あかる")) is None
