from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_admin_lesson_dropdown_uses_l10_short_label():
    src = read("frontend/src/content/admin/index.html")
    assert "function lessonShortLabel(l)" in src
    assert "'Bài ' + l.lesson_number" not in src
    assert src.count("label: lessonShortLabel(l)") == 2
    assert "$('lessonLabelV').textContent = lessonShortLabel(l)" in src
    assert "$('lessonLabelG').textContent = lessonShortLabel(l)" in src


def test_kanji_lesson_dropdown_uses_l_number():
    src = read("frontend/src/content/kanji/index.html")
    assert "\">L' + n + '</button>'" in src
    assert "currentLesson === 'all' ? 'Bài' : 'L' + currentLesson" in src
    assert "\">Bài ' + n + '</button>'" not in src


def test_generated_pages_carry_lesson_labels():
    for path in ("frontend/quan-tri.html", "frontend/content-only/admin.html"):
        html = read(path)
        assert "function lessonShortLabel(l)" in html, path
    for path in ("frontend/kanji.html", "frontend/content-only/kanji.html"):
        html = read(path)
        assert "\">L' + n + '</button>'" in html, path
