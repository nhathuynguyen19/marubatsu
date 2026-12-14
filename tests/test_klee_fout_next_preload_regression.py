"""Regression: không FOUT font Klee One khi Next qua từ khác subset.

Chủ tịch báo 01:46 15/12/2026: Next qua chữ khác, kanji cách viết hiện
font cũ vài mili giây rồi mới áp Klee One. Nguyên nhân: 11 subset woff2
unicode-range + font-display: swap, subset của từ kế tiếp chưa tải nên
fallback hiện trước. Sửa: preload document.fonts.load cách viết/cách đọc
của từ hiện tại + các từ kế tiếp trong hàng đợi (nền, dedupe) và cổng
hiện #wordForm khi font chưa sẵn (ẩn chữ, trần chờ ngắn, token chống từ
cũ) để không hiện font sai mà không chặn học.
"""
import os
import re

ROOT = os.path.join(os.path.dirname(__file__), "..")


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def test_study_preloads_klee_for_upcoming_queue_words():
    for rel in ("frontend/src/content/study/index.html",
                "frontend/content-only/study.html"):
        html = _read(rel)
        assert "function preloadUpcomingKleeFonts" in html, rel
        assert "document.fonts.load" in html, rel
        # preload cả cách viết lẫn cách đọc của từ trong hàng đợi
        assert re.search(r"preloadUpcomingKleeFonts[\s\S]{0,2000}?"
                         r"written_form[\s\S]{0,500}?reading", html), rel
        # renderWord (Next/chấm tự chuyển/đổi lọc) kích preload
        m = re.search(r"function renderWord\(\) \{([\s\S]*?)\n  \}\n", html)
        assert m and "preloadUpcomingKleeFonts" in m.group(1), rel


def test_wordform_gated_until_klee_ready_with_cap():
    for rel in ("frontend/src/content/study/index.html",
                "frontend/content-only/study.html"):
        html = _read(rel)
        assert "function gateWordFormKleeFont" in html, rel
        # chỉ ẩn khi fonts.check cho đúng chữ của từ chưa sẵn
        assert "document.fonts.check" in html, rel
        assert re.search(r"gateWordFormKleeFont[\s\S]{0,1500}?"
                         r"visibility\s*=\s*[\"']hidden[\"']", html), rel
        # trần chờ ngắn: không chặn học vô hạn khi mạng chậm/lỗi font
        assert re.search(r"gateWordFormKleeFont[\s\S]{0,2000}?"
                         r"setTimeout\([^,]+,\s*2[0-9][0-9]\)", html), rel
