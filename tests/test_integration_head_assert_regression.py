"""Khóa sửa port từ cây chuỗi cũ feedback-page/username-cooldown.

Test integration Postgres không khóa cứng revision head (chuỗi
migration dài dần) và mốc edited_at kanji >= foundations vì V22
backfill stroke_data đóng dấu lại bằng clock_timestamp().
"""
from pathlib import Path

SRC = Path("tests/test_integration_postgres.py").read_text(encoding="utf-8")


def test_integration_khong_khoa_cung_revision_head():
    assert 'assert heads == ["b6332c59e8d0"]' not in SRC
    assert SRC.count("assert len(heads) == 1") == 2


def test_integration_moc_kanji_khong_nho_hon_foundations():
    assert "assert ts_kanji == ts_found" not in SRC
    assert "assert ts_kanji >= ts_found" in SRC
