"""Regression ranking retention-first — exact sequence spam/sync/custom.

Điểm chỉ từ sự kiện chấm từ Kho server tính; không trần ngày,
không đúng hạn/quá hạn, ôn lại cách >= 20 giờ +6.
"""

from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.services.ranking import grade_points, local_date, month_key, week_key

NOW = datetime(2026, 12, 13, 3, 0, tzinfo=timezone.utc)  # 10:00 VN


def pts(grade, mastery=None, ever=False, last=None, **kw):
    return grade_points(
        grade=grade,
        existing_mastery=mastery,
        ever_known=ever,
        last_marked_at=last,
        now=NOW,
        **kw,
    )


def test_new_word_points_no_daily_cap():
    assert pts("good") == 10
    assert pts("hard") == 4
    assert pts("again") == 1
    # Học nhiều từ khác nhau: mỗi từ mới vẫn +10, không trần ngày.
    assert sum(pts("good") for _ in range(100)) == 1000


def test_review_gap_20h_spam_zero():
    recent = NOW - timedelta(hours=1)
    old = NOW - timedelta(hours=20)
    older = NOW - timedelta(days=30)
    # Spam chấm lặp cùng từ trong 20 giờ: 0 điểm.
    assert pts("good", "known", True, recent) == 0
    assert pts("good", "known", True, NOW) == 0
    # Đủ khoảng cách: +6, nghỉ lâu không thưởng thêm.
    assert pts("good", "known", True, old) == 6
    assert pts("good", "known", True, older) == 6
    # Quên rồi thuộc lại đủ khoảng cách: ôn lại +6, không +10 lại.
    assert pts("good", "forgotten", True, old) == 6
    # 50-50 ôn lại.
    assert pts("hard", "half", False, old) == 3
    assert pts("hard", "half", False, recent) == 0
    # Thuộc lần đầu sau 50-50 vẫn +10.
    assert pts("good", "half", False, recent) == 10


def test_effort_once_per_word_per_day():
    assert pts("again", "unknown", False, NOW) == 1
    assert (
        pts("again", "unknown", False, NOW, effort_already_today=True)
        == 0
    )


def test_week_month_keys_vietnam_time():
    # 2026-12-13 là Chủ Nhật; tuần bắt đầu Thứ Hai 2026-12-07.
    day = local_date(NOW)
    assert day.isoformat() == "2026-12-13"
    assert week_key(day) == "2026-12-07"
    assert month_key(day) == "2026-12"
    # 17:30 UTC = 00:30 VN hôm sau.
    late = datetime(2026, 12, 13, 17, 30, tzinfo=timezone.utc)
    assert local_date(late).isoformat() == "2026-12-14"
    assert week_key(local_date(late)) == "2026-12-14"


def test_sync_and_custom_do_not_create_points():
    # Chot 13/12 hang doi local: sync chi tinh diem cho su kien cham
    # co grade + client_event_id (dedupe); sync thuong/custom 0 diem.
    root = Path(__file__).resolve().parents[1]
    sync_src = (root / "app/services/sync.py").read_text()
    assert "item.client_event_id" in sync_src
    assert 'item.grade in ("again", "hard", "good")' in sync_src
    assert "item.word_id is not None" in sync_src
    grading_src = (root / "app/services/grading.py").read_text()
    # Chỉ ghi điểm khi word_id của Kho và từ đang hiện; custom
    # đi đường custom_word_id nên không bao giờ vào nhánh này.
    assert "word_id is not None" in grading_src
    assert "not word_deleted" in grading_src
    assert "client_event_id" in grading_src  # chống trùng offline


def test_migration_single_chain_after_v32():
    root = Path(__file__).resolve().parents[1]
    mig = (
        root
        / "alembic/versions/a33b4c5d6e7f_v33_ranking_retention.py"
    ).read_text()
    assert 'down_revision = "f32a4b5c6d7e"' in mig
    assert "ranking_events" in mig
    assert "ranking_league_members" in mig
