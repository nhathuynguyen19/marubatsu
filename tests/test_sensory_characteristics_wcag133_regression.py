"""WCAG 1.3.3 Sensory Characteristics.

Huong dan thao tac khong duoc chi dua vao hinh dang, mau sac hay vi tri
(vi du "bam ✏️ o dong ben duoi", "kanji gach vang", "bam vao day"):
phai neu ten nut/doi tuong de nguoi khong nhin thay mau/hinh/vi tri
van tim duoc dung cho.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _src(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_add_words_duplicate_error_names_edit_button():
    html = _src("frontend/src/content/add-words/index.html")
    assert "bấm ✏️ ở dòng bên dưới" not in html
    assert "nút “Sửa từ này”" in html


def test_lookup_mini_hint_does_not_rely_on_underline_color():
    html = _src("frontend/src/content/lookup/index.html")
    assert "kanji gạch vàng" not in html
    assert "bấm từng chữ kanji" in html


def test_study_tour_names_course_picker_not_just_here():
    html = _src("frontend/src/content/study/index.html")
    assert "Bấm vào đây để đổi khóa" not in html
    assert "nút chọn khóa học" in html


def test_chatbot_page_names_mascot_button():
    html = _src("frontend/src/content/chatbot/index.html")
    assert "chatbot nằm ở bong bóng linh vật góc phải dưới — bấm để mở" not in html
    assert "nút linh vật chatbot" in html
