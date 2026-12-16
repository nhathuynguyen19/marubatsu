"""WCAG 2.5.1 Pointer Gestures + 2.5.4 Motion Actuation.

Moi thao tac dung con tro phai lam duoc bang mot diem cham/bam don
gian, khong bat buoc cu chi da diem (pinch hai ngon) hay cu chi theo
duong di, tru khi duong di la thiet yeu (viet tay tren canvas).
Marubatsu: keo sheet/panel chuong dong bang nut X, keo hang goi y
chatbot bang nut >, keo tay nam cot bang ban phim slider/bam track,
keo xuong tai lai bang nut footer, giu the xem nhanh bang bam lat.
Khong co chuc nang kich hoat bang lac/nghieng thiet bi (2.5.4) va
viewport khong khoa pinch-zoom. Khoa chong troi.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HASHED = re.compile(r"\.[0-9a-f]{10,}\.js$")


def _sources():
    for p in (ROOT / "frontend/src").rglob("*"):
        if p.suffix in {".html", ".js"}:
            yield p
    for p in (ROOT / "frontend/assets").glob("*.js"):
        if HASHED.search(p.name) or ".min." in p.name:
            continue
        yield p


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8", errors="ignore")


def test_no_motion_actuation_apis():
    # 2.5.4: khong kich hoat chuc nang bang lac/nghieng/di chuyen
    # thiet bi; neu sau nay them phai co cach tat + duong thay the.
    pat = re.compile(
        r"devicemotion|deviceorientation|DeviceMotionEvent|"
        r"DeviceOrientationEvent|requestPermission\s*\(\s*\)\s*\.then",
        re.I)
    offenders = [str(p.relative_to(ROOT)) for p in _sources()
                 if pat.search(p.read_text(encoding="utf-8", errors="ignore"))]
    assert offenders == []


def test_no_multipoint_gesture_apis():
    # 2.5.1: khong bat buoc cu chi da diem; cam gesture events rieng
    # cua Safari va kiem tra so ngon cham de kich hoat chuc nang.
    pat = re.compile(
        r"gesturestart|gesturechange|gestureend|"
        r"\.touches\.length\s*(?:>=|===|==|>)\s*[2-9]|"
        r"changedTouches\.length\s*(?:>=|===|==|>)\s*[2-9]")
    offenders = [str(p.relative_to(ROOT)) for p in _sources()
                 if pat.search(p.read_text(encoding="utf-8", errors="ignore"))]
    assert offenders == []


def test_viewport_does_not_block_pinch_zoom():
    for p in (ROOT / "frontend/src").rglob("*.html"):
        text = p.read_text(encoding="utf-8", errors="ignore")
        for m in re.finditer(r'name="viewport"[^>]*content="([^"]*)"', text):
            content = m.group(1).lower()
            assert "user-scalable=no" not in content, p
            assert "maximum-scale" not in content, p


def test_path_gestures_have_single_pointer_alternatives():
    # Keo xuong tai lai -> nut footer mot cham.
    assert "Tải lại trang" in _read("frontend/src/partials/footer.html")
    # Keo ngang hang goi y chatbot -> nut > mot cham.
    assert "mb-suggestions-next" in _read("frontend/assets/chatbot.js")
    # Keo tay nam cot Ghi chep -> slider ban phim.
    add_words = _read("frontend/src/content/add-words/index.html")
    assert 'role="slider"' in add_words
    assert "keydown" in add_words
    # Keo dong sheet chatbot/panel chuong -> nut dong + Escape.
    chatbot = _read("frontend/assets/chatbot.js")
    assert "Escape" in chatbot
    announcements = _read("frontend/assets/announcements.js")
    assert "Escape" in announcements


def test_second_finger_cancels_pull_refresh_instead_of_requiring_it():
    # Ngon thu hai (pinch/zoom) huy keo tai lai, khong phai dieu kien
    # kich hoat; chi con tro chinh moi bat dau cu chi.
    pull = _read("frontend/assets/pull-refresh.js")
    assert "e.isPrimary === false" in pull
    assert "resetPull(false)" in pull
