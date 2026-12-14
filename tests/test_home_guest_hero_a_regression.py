"""Regression hero khach A 'San pham len san khau' (Chu tich chon 15/12/2026).

Khoa exact-sequence trang chu khach: linh vat chao + the hoc thu
cham/lat/cham thu trong man hinh dau, CTA noi bat, so lieu dong
database khong lap 108/4.269 o cot phu, khong preview anh bi cat.
The thu la demo thuan client: khong ghi tien do/FSRS/ranking.
Trang thai buoi do/den han/dang nhap (hero nhiem vu main) giu nguyen.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "frontend/src/content/home/index.html"
GEN = ROOT / "frontend/home.html"
GEN_INDEX = ROOT / "frontend/content-only/home.html"


def _src():
    return SRC.read_text(encoding="utf-8")


def test_guest_stage_mascot_and_demo_card():
    s = _src()
    assert 'id="homeGuestStage"' in s
    assert "chatbot-mascot-idle.gif" in s
    assert "chatbot-mascot-idle-front.png" in s  # reduced-motion PNG tinh
    assert 'media="(prefers-reduced-motion: reduce)"' in s
    assert 'id="homeDemoCard"' in s
    assert 'aria-expanded="false"' in s
    assert "彼女" in s and "かのじょ" in s
    for grade in ("unknown", "half", "known"):
        assert f'data-demo-grade="{grade}"' in s
    assert 'id="homeDemoLive"' in s and 'aria-live="polite"' in s
    assert "không ghi tiến độ" in s


def test_demo_never_writes_progress():
    s = _src()
    demo = s.split("The hoc thu hero khach", 1)[1]
    for banned in ("localStorage.setItem", "sessionStorage.setItem",
                   "/study/grade", "fetch(", "XMLHttpRequest"):
        assert banned not in demo, banned
    assert "data-demo-grade" in s
    assert "aria-pressed" in s


def test_no_duplicate_counts_or_cropped_preview():
    s = _src()
    # Cot phu khach la the demo; khong lap lessons/words nhu 108/4.269,
    # khong anh preview bi cat object-fit.
    assert "gioi-thieu-the-hoc.png" not in s
    assert 'id="homeStatDue"' in s  # trang thai ca nhan van con
    side = s.split('class="side"', 1)[1].split('class="counts"', 1)[0]
    assert 'data-count="lessons"' not in side
    assert 'data-count="words"' not in side
    # Hang counts dong database van du 6 muc.
    for key in ("lessons", "words", "grammar_points", "kanji",
                "written_characters", "foundations"):
        assert f'data-count="{key}"' in s
    assert "108" not in s and "4.269" not in s and "4269" not in s


def test_guest_cta_and_task_states_preserved():
    s = _src()
    assert "Học thử ngay · Miễn phí" in s
    assert "#B45309" in s  # CTA ho phach dam, trang tren nen 5.02:1
    assert "Tiếng Nhật khó" in s and "có Marubatsu" in s
    # Hero nhiem vu main khong hoi quy.
    for marker in ("Buổi học đang dở", "từ đang chờ", "Chọn bài",
                   "marubatsu-grade-cache-v1", "marubatsu-study-state-v1"):
        assert marker in s


def test_generated_home_has_guest_stage():
    for path in (GEN, GEN_INDEX):
        g = path.read_text(encoding="utf-8")
        assert 'id="homeDemoCard"' in g, path
        assert "chatbot-mascot-idle" in g, path


def test_mascot_chat_bubble_tail_points_at_mascot():
    """Polish 02:29 15/12: loi chao la bong bong chat co duoi chi vao
    linh vat (ben trai bong bong moi co), khong phai pill tron."""
    s = _src()
    assert ".hm .mascot-bubble{position:relative" in s
    assert ".hm .mascot-bubble::after{" in s
    tail = s.split(".hm .mascot-bubble::after{", 1)[1].split("}", 1)[0]
    assert "left:-" in tail  # duoi o canh trai, huong ve linh vat
    assert "border-right-color:#fff" in tail  # mui tam giac chi sang trai
    assert "top:50%" in tail
    assert "Chào bạn! Chạm vào thẻ học thử xem sao." in s


def test_demo_card_neutral_palette_and_compact_grades():
    """The thu giam mau me: palette xam/xanh xam trung tinh, nut cham
    gon/ it bao hoa, vung cham >=44px, phan biet bang cham mau tram +
    trang thai pressed dam, tuong phan chu nen dam."""
    s = _src()
    for saturated in ("#FEF2F2", "#B91C1C", "#FECACA", "#FFFBEB",
                      "#FDE68A", "#F0FDF4", "#BBF7D0", "#FCA5A5",
                      "#FCD34D", "#86EFAC"):
        assert saturated not in s, saturated
    assert ".hm .demo-flip{width:100%;border:1px solid var(--border-2)" in s
    assert ".hm .demo-grades button{min-height:46px" in s
    assert ".hm .demo-grades button{min-height:44px}" in s  # mobile
    assert 'button[aria-pressed="true"]{background:#334155;color:#fff' in s
    for cls in ("g-unknown", "g-half", "g-known"):
        assert f".hm .demo-grades .{cls}::before" in s  # cham mau tram phan biet
