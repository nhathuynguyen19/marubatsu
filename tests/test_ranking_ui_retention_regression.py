"""Regression UI ranking retention-first (13/12/2026).

Khoa exact-sequence: mac dinh period=week, doi tab goi dung period,
vung len/xuong chi o tuan, dong minh highlight, empty state,
Minimal an banner/podium/legend, khong chu han on/tran ngay.
Source + generated xep-hang/content-only phai cung noi dung.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/src/content/ranking/index.html").read_text(encoding="utf-8")
GEN = (ROOT / "frontend/xep-hang.html").read_text(encoding="utf-8")
CONLY = (ROOT / "frontend/content-only/ranking.html").read_text(encoding="utf-8")


def test_tabs_default_week_and_period_api():
    for html in (SRC, GEN, CONLY):
        assert 'data-period="week"' in html
        assert 'data-period="month"' in html
        assert 'data-period="lifetime"' in html
        assert "var PERIOD = 'week'" in html
        assert "/ranking/data?limit=100&period=" in html
        assert "load(b.dataset.period)" in html
        assert "LOAD_SEQ" in html  # doi tab nhanh bo ket qua cu


def test_zones_only_week_and_me_highlight():
    assert "if (PERIOD === 'week' && !empty)" in SRC
    assert "if (rank <= 5) zone = ' rk-zone-up'" in SRC
    assert "n > 10 && idx >= n - 5" in SRC
    assert "VÙNG LÊN LEAGUE · TOP 5" in SRC
    assert "VÙNG XUỐNG LEAGUE · CUỐI BẢNG" in SRC
    assert "u.is_me ? ' rk-me'" in SRC
    assert "(bạn)" in SRC
    # dong hang hien theo u.rank, khong theo vi tri
    assert "var rank = u.rank || idx + 1" in SRC


def test_banner_goal_gap_empty_minimal():
    assert "MY_EXTRA.league_name" in SRC
    assert "goal_done" in SRC and "goal_target" in SRC
    assert "points_to_next_rank" in SRC
    assert 'id="rankEmpty"' in SRC and 'href="/study"' in SRC
    assert "isEmptyPeriod" in SRC
    assert "marubatsu-study-minimal-v1" in SRC
    assert "#rkMain.rk-minimal .rk-banner" in SRC
    # hidden phai thang display:flex cua .rk-banner (QA live 13/12:
    # tuan trong/tron doi hien thanh xanh rong khi banner an)
    assert ".rk-banner[hidden] { display: none; }" in SRC
    assert "#rkMain.rk-minimal #podiumWrap" in SRC


def test_no_deadline_or_daily_cap_wording():
    for bad in ("quá hạn", "đúng hạn", "hạn ôn", "trần ngày", "trần điểm"):
        assert bad not in SRC, bad
    assert "không giới hạn điểm mỗi ngày" in SRC
    # lifetime giu words/times, week/month points/study_days
    assert "từ thuộc" in SRC and "ngày học" in SRC and "điểm" in SRC
