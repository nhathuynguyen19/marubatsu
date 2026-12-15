"""Tra khoa theo ma phai strip + chuan hoa hoa thuong khoa tra cuu.

Ma khoa luu canonical chu hoa (vd 'A2-3'), nhung
GET /catalog/courses/by-code/{code} ->
CatalogService.get_course_by_code truyen nguyen van xuong get_by_code:
truy van chu thuong 'a2-3' hoac thua khoang trang hai dau tra 404 du
khoa ton tai -- cung lop loi khoa tra cuu chua chuan hoa nhu tra tu
theo cap #812 / tra ky tu #815.
"""
from __future__ import annotations

from tests.world import run, seed_basic


def test_course_code_lowercase_query_finds_course():
    w = seed_basic()
    found = run(w.catalog.get_course_by_code("a2-3"))
    assert found is not None and found.id == w.course_a2_3.id
    found = run(w.catalog.get_course_by_code("A2-3"))
    assert found is not None and found.id == w.course_a2_3.id
    found = run(w.catalog.get_course_by_code("a1-1"))
    assert found is not None and found.id == w.course_a1_1.id


def test_course_code_whitespace_query_finds_course():
    w = seed_basic()
    found = run(w.catalog.get_course_by_code(" A2-3 "))
    assert found is not None and found.id == w.course_a2_3.id
    found = run(w.catalog.get_course_by_code("\ta2-4\n"))
    assert found is not None and found.id == w.course_a2_4.id
    # Khoang trang toan chieu U+3000 hai dau cung cat nhu strip thuong.
    found = run(w.catalog.get_course_by_code("　A2-3　"))
    assert found is not None and found.id == w.course_a2_3.id
    # NBSP U+00A0 hai dau cung cat nhu strip thuong.
    found = run(w.catalog.get_course_by_code(" a2-3 "))
    assert found is not None and found.id == w.course_a2_3.id


def test_course_code_inner_space_and_unknown_unchanged():
    w = seed_basic()
    # Khoang trang ben trong giu nguyen: khong khop ma khong co no.
    assert run(w.catalog.get_course_by_code("A2 -3")) is None
    assert run(w.catalog.get_course_by_code("A2-9")) is None
    assert run(w.catalog.get_course_by_code("   ")) is None
    # Fullwidth khong chuan hoa: khong khop, tra None an toan.
    assert run(w.catalog.get_course_by_code("Ａ２-３")) is None
