"""Khóa dedupe/scope_key chứa ký tự định dạng vô hình/bidi (Cf).

Đúng trình tự lỗi: client chấm Thuộc kèm client_event_id
"evt\\u200b-1" (zero-width), response mất, gửi lại "evt-1" —
trước đây hai khóa dedupe khác nhau nên transition tiến độ +
điểm áp lần hai; id toàn Cf truthy nên mọi lần chấm dùng
chung một khóa, lần chấm khác bị coi là retry. scope_key
"study\\ufeff" và "study" tạo hai dòng user_study_state riêng,
hai máy lệch vị trí học/checkpoint; scope_key toàn Cf qua
kiểm trống thành dòng rác. Nay loại Cf rồi strip ở cả hai
khóa; khoảng trắng bên trong giữ nguyên.
"""

from __future__ import annotations

import pytest

from app.services.errors import ValidationError
from app.services.ranking import clean_client_event_id
from app.services.study_state import clean_scope_key
from app.services.sync import StatePushItem
from tests.test_grade_retry_idempotent import StubRecorder, _grade
from tests.world import USER1, run, seed_basic, utc

ZWSP = "\u200b"
BOM = "\ufeff"
RLO = "\u202e"
LRI = "\u2066"


def test_clean_client_event_id_format_chars():
    assert clean_client_event_id(f"evt{ZWSP}-1") == "evt-1"
    assert clean_client_event_id(f"{BOM}evt-1{RLO}") == "evt-1"
    assert clean_client_event_id(f"{ZWSP}{BOM}{LRI}") is None
    assert clean_client_event_id(f" {ZWSP} ") is None
    assert clean_client_event_id("evt-1") == "evt-1"
    # Khoảng trắng bên trong là một phần của id, giữ nguyên.
    assert clean_client_event_id(f" a{ZWSP} b ") == "a b"


def test_retry_format_char_client_event_id_keeps_progress():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    first = _grade(w, w.w_akarui, f"evt{ZWSP}-1", utc(2026, 12, 14))
    assert (first.mastery_level, first.reps) == ("known", 1)

    retry = _grade(w, w.w_akarui, "evt-1", utc(2026, 12, 16))
    assert retry.reps == 1
    assert retry.last_marked_at == utc(2026, 12, 14)
    assert w.grading._ranking.calls == 1


def test_all_format_char_client_event_id_grades_again():
    w = seed_basic()
    w.grading._ranking = StubRecorder()
    _grade(w, w.w_akarui, ZWSP, utc(2026, 12, 14))
    row = _grade(w, w.w_akarui, BOM, utc(2026, 12, 16))
    assert row.reps == 2
    assert row.last_marked_at == utc(2026, 12, 16)


def test_clean_scope_key_format_chars():
    assert clean_scope_key(f"study{BOM}") == "study"
    assert clean_scope_key(f"{ZWSP}stu{RLO}dy") == "study"
    assert clean_scope_key("study") == "study"
    # Khoảng trắng bên trong giữ nguyên: scope khác hẳn.
    assert clean_scope_key(f"study{ZWSP} a") == "study a"
    with pytest.raises(ValidationError):
        clean_scope_key(f"{ZWSP}{BOM}")
    with pytest.raises(ValidationError):
        clean_scope_key(f" {LRI} ")


def test_save_get_scope_key_format_chars_same_row():
    w = seed_basic()
    saved = run(w.study_state.save_state(
        USER1, f"study{BOM}", checkpoint={"word_index": 3},
    ))
    assert saved.scope_key == "study"

    got = run(w.study_state.get_state(USER1, "study"))
    assert got is not None
    assert got.checkpoint == {"word_index": 3}

    run(w.study_state.save_state(
        USER1, f"{ZWSP}study", checkpoint={"word_index": 5},
    ))
    rows = run(w.study_state.list_states(USER1))
    assert [r.scope_key for r in rows] == ["study"]
    assert rows[0].checkpoint == {"word_index": 5}


def test_scope_key_all_format_chars_rejected():
    w = seed_basic()
    with pytest.raises(ValidationError):
        run(w.study_state.save_state(USER1, f"{ZWSP}{BOM}"))
    with pytest.raises(ValidationError):
        run(w.sync.push(
            user_id=USER1, progress=[],
            states=[StatePushItem(
                scope_key=LRI, updated_at=utc(2026, 12, 10),
            )],
            slim=True,
        ))
    assert run(w.study_state.list_states(USER1)) == []


def test_sync_push_scope_key_format_chars_merges_same_row():
    w = seed_basic()
    run(w.study_state.save_state(
        USER1, "study", checkpoint={"word_index": 1},
    ))
    out = run(w.sync.push(
        user_id=USER1, progress=[],
        states=[StatePushItem(
            scope_key=f"study{RLO}",
            checkpoint={"word_index": 9},
            updated_at=utc(2026, 12, 10),
        )],
        slim=True, pull_since=utc(2026, 12, 1),
    ))
    assert [s.scope_key for s in out.study_states] == ["study"]
    rows = run(w.study_state.list_states(USER1))
    assert [r.scope_key for r in rows] == ["study"]
    assert rows[0].checkpoint == {"word_index": 9}
