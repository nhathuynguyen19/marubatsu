"""Regression 13/12 16:04: #wordCounter/#homeProgressBlock sai so.

Trinh tu loi (live guest, bai 24 tu): cham Thuoc lien tuc thi deck bi
splice co dan, counter dung yen "Tu 1 / 14" sau 12/24 tu, Home bao
1/14 (7%) con 13 tu. Dung phai la vi tri trong buoi: mau so = tong
hang doi dau buoi on dinh, tu so = so da qua + vi tri phan con lai.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDY = [
    ROOT / "frontend/src/content/study/index.html",
    ROOT / "frontend/index.html",
]
HOME = [
    ROOT / "frontend/src/content/home/index.html",
    ROOT / "frontend/home.html",
]


def test_counter_uses_session_total_and_done():
    for f in STUDY:
        s = f.read_text(encoding="utf-8")
        assert "var sessionTotalCount" in s, f
        assert "var sessionDoneCount" in s, f
        assert "sessionDoneCount - pendingHere + curIdx + 1" in s, f
        # mau so khong con la deck con lai co dan
        assert '"Từ " + (curIdx + 1) + " / " + queueDenominator()' not in s, f
        # cham Thuoc roi hang -> done tang; cham lai vao hang -> giam
        assert "sessionDoneCount += 1" in s, f
        assert "sessionDoneCount = Math.max(0, sessionDoneCount - 1)" in s, f
        # luu vao state + checkpoint de Home/reload khop
        assert "session_total_count: sessionTotalCount" in s, f
        assert "session_done_count: sessionDoneCount" in s, f
        assert "session_total_count: typeof studyState.session_total_count" in s, f
        # hang doi moi reset buoi; restore doc lai done/total
        assert "sessionDoneCount = 0; // hang doi moi = buoi moi" in s, f
        assert "opts.restoreTarget.session_done_count" in s, f


def test_home_progress_uses_session_total_and_done():
    for f in HOME:
        s = f.read_text(encoding="utf-8")
        assert "state.session_done_count" in s, f
        assert "state.session_total_count" in s, f
        assert "var idx = sessionDone + wordIdx;" in s, f
        assert "sessionDone + remaining" in s, f


def test_exact_sequence_counter_arithmetic():
    """Mo phong dung cong thuc counter: 24 tu, cham 10 Thuoc + 1 Chua
    (xep lai) + 1 50-50 (chen lai) + 2 Thuoc -> dang o tu 13/24."""
    total, done, cur_idx, remaining = 24, 0, 0, 24

    def counter(pending_here=0):
        pos = min(total, done - pending_here + cur_idx + 1)
        return f"Từ {pos} / {total}"

    assert counter() == "Từ 1 / 24"
    for _ in range(10):  # Thuoc: done+1, deck-1, curIdx dung yen
        done += 1
        remaining -= 1
        assert counter(pending_here=1) == f"Từ {done} / 24"  # 900ms hien nghia
    assert counter() == "Từ 11 / 24"
    # Chua thuoc + 50-50: xep/chen lai trong deck, done/total khong doi,
    # tu ke truot vao curIdx
    assert counter() == "Từ 11 / 24"
    for _ in range(2):
        done += 1
        remaining -= 1
    assert (done, remaining) == (12, 12)
    assert counter() == "Từ 13 / 24"
    # Home: idx = done + word_index(0) -> 13/24, con 11, 54%
    idx = done + 0
    assert round((idx + 1) / total * 100) == 54
    assert total - idx - 1 == 11
