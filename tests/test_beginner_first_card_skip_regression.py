"""#beginnerFirstCard Bỏ qua không biến mất (Chủ tịch báo live 10:38 15/12/2026).

Exact-sequence đã tái hiện bằng QA Playwright
(kiem-thu-scripts/qa-beginner-first-card-skip-20261215.py, 0/12 trước sửa):
1. Trang chủ -> chuyển tab Học: tab-shell bỏ qua beginner-guide.js đã nạp
   nên nút Bỏ qua/Xem hướng dẫn trong fragment mới không có listener,
   bấm không ghi seen; thẻ vẫn hiện vì CSS display:flex đè [hidden].
2. Vào thẳng /study: Bỏ qua ghi seen + hidden=true nhưng computed display
   vẫn flex nên div không biến mất; margin-top 16px (space-y) lệch với
   đường chuyển tab 0px (hidden nên space-y không áp).
Test này khóa source để hai nguyên nhân không quay lại; QA khóa hành vi
computed display/margin-top thật ở 390/768/1440 sáng/tối+Minimal+khách.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
GUIDE = (ROOT / "frontend/assets/beginner-guide.js").read_text(encoding="utf-8")


def test_hidden_actually_hides_card_and_home_link():
    # display:flex/inline-flex thắng [hidden]{display:none} của app.css,
    # phải có rule khóa lại cho cả thẻ lần đầu và dòng trang chủ.
    assert "#beginnerFirstCard[hidden],.bg-open-link[hidden]{display:none}" in GUIDE
    assert "#beginnerFirstCard{display:flex" in GUIDE
    assert "card.hidden = seen() || hasProgress()" in GUIDE
    assert "home.hidden = hasProgress()" in GUIDE


def test_click_delegation_survives_tab_shell_fragment_swap():
    # Không gắn listener trực tiếp lên nút (fragment mới sẽ mất listener),
    # nghe click ở document cho cả mở hướng dẫn và Bỏ qua.
    assert 'document.addEventListener("click"' in GUIDE
    assert 't.closest("[data-beginner-guide-open]")' in GUIDE
    assert 't.closest("#beginnerFirstSkip")' in GUIDE
    assert 'querySelectorAll("[data-beginner-guide-open]")' not in GUIDE
    assert '$("beginnerFirstSkip")' not in GUIDE


def test_refresh_on_view_shown_and_no_duplicate_init():
    assert 'window.addEventListener("marubatsu:view-shown", refreshFirstCard)' in GUIDE
    assert "if (window.MarubatsuBeginnerGuide)" in GUIDE
    assert "window.MarubatsuBeginnerGuide.refresh(); return;" in GUIDE


def test_skip_marks_seen_and_returns_focus():
    assert "markSeen();" in GUIDE
    assert 'var info = $("topInfoBtn"); if (info) info.focus();' in GUIDE
    assert 'lsSet(KEY, new Date().toISOString()); refreshFirstCard();' in GUIDE
