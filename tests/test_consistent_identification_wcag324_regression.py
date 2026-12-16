"""WCAG 3.2.4 Consistent Identification.

Cung chuc nang tren cac trang phai cung nhan nhan dien:
- Xoa: Ghi chep dung "Xoa" (truoc day "Xoa" dau nga trong khi modal loi
  cung trang + Admin/Ho so/chatbot dung "Xoa").
- Sua: nut sua icon Ghi chep "Sua tu nay" nhu modal loi/Admin/thong bao
  (truoc day "Chinh sua").
- Sao chep cach viet: modal tu Tra cuu cung nhan voi Hoc/modal mini
  (truoc day "Sao chep chu"); modal Kanji giu "Sao chep chu" vi doi
  tuong la mot chu kanji.
- Nghe cach doc: Hoc cung nhan voi modal mini (truoc day
  "Nghe cach doc cua tu nay"/title "Nghe").
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADD = (ROOT / "frontend/src/content/add-words/index.html").read_text(encoding="utf-8")
LOOKUP = (ROOT / "frontend/src/content/lookup/index.html").read_text(encoding="utf-8")
STUDY = (ROOT / "frontend/src/content/study/index.html").read_text(encoding="utf-8")
KANJI = (ROOT / "frontend/src/partials/kanji-modal.html").read_text(encoding="utf-8")


def test_delete_label_consistent_xoa():
    assert "Xoá" not in ADD and "xoá" not in ADD
    assert 'id="deleteModalTitle"' in ADD and ">Xóa từ này?</h2>" in ADD
    assert "'Xóa từ này'" in ADD


def test_edit_label_consistent_sua():
    assert "Chỉnh sửa" not in ADD
    assert "btn.title = 'Sửa'" in ADD
    assert "'Sửa từ này'" in ADD


def test_copy_written_form_label_consistent():
    assert 'data-copy-target="wordModalWord" aria-label="Sao chép cách viết" title="Sao chép cách viết"' in LOOKUP
    assert 'id="miniCopy" class="mini-iconbtn" aria-label="Sao chép cách viết"' in LOOKUP
    assert 'id="copyWordBtn"' in STUDY and 'aria-label="Sao chép cách viết"' in STUDY
    # Modal Kanji: doi tuong la mot chu kanji, giu nguyen.
    assert 'data-kanji-copy-target="kanjiModalChar" aria-label="Sao chép chữ"' in KANJI


def test_listen_reading_label_consistent():
    assert 'id="listenBtn" class="card-bubble-btn" aria-label="Nghe cách đọc" aria-pressed="false" title="Nghe cách đọc"' in STUDY
    assert ': "Nghe cách đọc"' in STUDY and ': "Nghe"' not in STUDY
    assert 'id="miniListen" class="mini-iconbtn" aria-label="Nghe cách đọc"' in LOOKUP
