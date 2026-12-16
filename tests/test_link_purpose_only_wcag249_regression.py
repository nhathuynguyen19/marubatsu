"""WCAG 2.4.9 Link Purpose (Link Only): muc dich link tach khoi ngu canh.

Loi that (ra 16/12/2026): 6 the khoa o Gioi thieu (A1-1..A2-4) moi the
co summary "Xem muc luc bai" giong het va 10 chip "Bai 1..10" giong het
(title cung chi "Bai N"). Trong danh sach link cua trinh doc man hinh,
60 link + 6 summary khong phan biet duoc thuoc khoa nao. Ten truy cap
phai bat dau dung chu nhin thay (Label in Name 2.5.3) kem ten khoa.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FE = ROOT / "frontend"
SRC = (FE / "src" / "content" / "gioi-thieu" / "index.html").read_text(encoding="utf-8")
COURSES = ["Marugoto A1-1", "Marugoto A1-2", "Marugoto A2-1",
           "Marugoto A2-2", "Marugoto A2-3", "Marugoto A2-4"]


def _cards():
    # Moi the khoa: tu course-name den het details.lessons cua the do.
    parts = re.split(r'class="course-name">', SRC)[1:]
    cards = []
    for part in parts:
        name = part.split("<", 1)[0].strip()
        cards.append((name, part))
    return cards


def test_six_course_cards_present():
    assert [name for name, _ in _cards()] == COURSES


def test_lesson_chips_named_with_course():
    for name, card in _cards():
        chips = re.findall(r'<a href="/study"[^>]*>(Bài \d+)</a>', card)
        assert chips == ["Bài %d" % i for i in range(1, 11)], name
        for i in range(1, 11):
            label = 'aria-label="Bài %d · %s"' % (i, name)
            assert label in card, (name, i)


def test_lesson_summary_named_with_course():
    for name, card in _cards():
        assert 'aria-label="Xem mục lục bài %s"' % name in card, name


def test_no_bare_lesson_chip_titles():
    # title cu chi "Bai N" trung lap 6 lan, khong phan biet khoa.
    assert not re.search(r'<a href="/study" title="Bài \d+">', SRC)


def test_generated_page_carries_labels():
    page = (FE / "gioi-thieu.html").read_text(encoding="utf-8")
    for name in COURSES:
        assert 'aria-label="Bài 1 · %s"' % name in page, name
        assert 'aria-label="Xem mục lục bài %s"' % name in page, name
