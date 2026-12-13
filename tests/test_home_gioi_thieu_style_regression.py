"""Regression Home theo ngon ngu /gioi-thieu (Chu tich chon mock 12/12).

Khoa: thong diep 2 dong + CTA khach, counts DONG tu database
(span[data-count], khong ghi cung so dich), hero 3 trang thai
that tu cache local (buoi do Hoc tiep / den han On / khach Hoc thu),
guard cache tai khoan khac, icon mot mau (khong emoji nhieu mau),
6 khoa, khoi tai khoan an khi da dang nhap.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = [
    ROOT / "frontend/src/content/home/index.html",
    ROOT / "frontend/home.html",
    ROOT / "frontend/content-only/home.html",
]


def _texts():
    return [(p, p.read_text(encoding="utf-8")) for p in HOME]


def test_home_counts_and_message_no_stale_numbers():
    for path, text in _texts():
        for key in ("courses", "lessons", "words", "grammar_points",
                    "kanji", "written_characters", "foundations"):
            assert f'data-count="{key}"' in text, (path, key)
        for stale in ("2.998", "2.991", "2.984", "2.368"):
            assert stale not in text, (path, stale)
        assert "2.426" not in text, path
        assert ">982<" not in text, path
        assert "Tiếng Nhật khó" in text, path
        assert "Bí kíp học Marugoto" in text, path
        assert "Học thử ngay · Miễn phí" in text, path


def test_home_hero_states_from_local_cache():
    for path, text in _texts():
        # nguon du lieu that: grade-cache + study-state, guard chu cache
        assert "marubatsu-grade-cache-v1" in text, path
        assert "marubatsu-study-state-v1" in text, path
        assert "marubatsu-grade-cache-owner-v1" in text, path
        # 3 trang thai + 1 CTA chinh moi trang thai
        assert "Buổi học đang dở" in text, path
        assert "Học tiếp trên máy này" in text, path
        assert "từ đến hạn" in text, path
        assert "Chọn bài để học" in text, path
        assert 'id="homePrimaryCta"' in text, path
        assert text.count('class="btn btn-primary" id="homePrimaryCta"') == 1, path


def test_home_shortcuts_courses_no_emoji_icons():
    for path, text in _texts():
        for href in ("/study", "/grammar", "/foundations", "/lookup", "/add-words", "/kana"):
            assert f'href="{href}"' in text, (path, href)
        for course in ("A1-1", "A1-2", "A2-1", "A2-2", "A2-3", "A2-4"):
            assert course in text, (path, course)
        for emoji in ("📖", "✍️", "🧱", "🔍", "➕", "🔤"):
            assert emoji not in text, (path, emoji)
        assert 'id="homeRegisterCta"' in text, path
        assert 'id="homeLoginLink"' in text, path
