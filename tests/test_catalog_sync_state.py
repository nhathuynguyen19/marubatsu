"""Test CatalogService, StudyStateService, SyncService."""

import pytest

from app.services.errors import NotFoundError, ValidationError
from tests.world import USER1, USER2, run, seed_basic, utc


# -- Catalog ------------------------------------------------------------


def test_list_words_in_lesson_dedups_origin_and_link():
    w = seed_basic()
    # A1-1/L1: あかるい là từ chính (lesson_id) + có occurrence gốc.
    words = run(w.catalog.list_words_in_lesson(w.lesson_a1_l1.id))
    ids = [x.id for x in words]
    assert ids.count(w.w_akarui.id) == 1
    # A1-1/L2: あかるい là link + 高い là từ chính.
    words = run(w.catalog.list_words_in_lesson(w.lesson_a1_l2.id))
    ids = {x.id for x in words}
    assert ids == {w.w_akarui.id, w.w_takai.id}


def test_list_by_ids_batch_and_empty():
    # Batch 1 query thay N+1 get_by_id trong list_words_in_lesson.
    from uuid import uuid4

    w = seed_basic()
    rows = run(w.words.list_by_ids([w.w_takai.id, w.w_akarui.id]))
    assert {r.id for r in rows} == {w.w_akarui.id, w.w_takai.id}
    assert run(w.words.list_by_ids([])) == []
    assert run(w.words.list_by_ids([uuid4()])) == []


def test_list_words_in_lesson_skips_soft_deleted_link():
    # Từ liên kết đã xóa mềm thì batch list_by_ids (lọc visibility
    # như get_by_id) phải bỏ qua — bài L2 chỉ còn từ chính 高い.
    from uuid import uuid4

    w = seed_basic()
    run(w.words_svc.soft_delete_word(word_id=w.w_akarui.id, is_admin=True))
    words = run(w.catalog.list_words_in_lesson(w.lesson_a1_l2.id))
    assert {x.id for x in words} == {w.w_takai.id}
    # Từ chính của bài gốc cũng bị ẩn theo.
    words = run(w.catalog.list_words_in_lesson(w.lesson_a1_l1.id))
    assert {x.id for x in words} == set()


def test_find_word_by_pair_and_occurrences():
    w = seed_basic()
    found = run(w.catalog.find_word_by_pair("あかるい", "あかるい"))
    assert found.id == w.w_akarui.id
    # Luật trùng chỉ theo written_form: reading lệch vẫn trả bản
    # cùng mặt chữ (ưu tiên khớp reading, sau đó bản cũ nhất).
    assert run(w.catalog.find_word_by_pair("あかるい", "あかる")).id == w.w_akarui.id
    assert run(w.catalog.find_word_by_pair("あかる", "あかる")) is None
    occs = run(w.catalog.list_occurrences_of_word(w.w_akarui.id))
    assert {o.lesson_id for o in occs} == {
        w.lesson_a1_l1.id,
        w.lesson_a1_l2.id,
        w.lesson_a2_3_l1.id,
    }


def test_catalog_hides_soft_deleted():
    w = seed_basic()
    run(w.words_svc.soft_delete_word(word_id=w.w_takai.id, is_admin=True))
    assert run(w.catalog.get_word(w.w_takai.id)) is None
    assert run(w.catalog.find_word_by_pair("高い", "たかい")) is None


def test_characters_of_word_in_position_order():
    w = seed_basic()
    c1 = w.character("あ", "hiragana")
    c2 = w.character("か", "hiragana")
    w.word_character(w.w_akarui, c2, 2)
    w.word_character(w.w_akarui, c1, 1)
    chars = run(w.catalog.list_characters_of_word(w.w_akarui.id))
    assert [c.position_in_word for c in chars] == [1, 2]
    assert run(w.catalog.get_character("あ")).id == c1.id
    hiragana = run(w.catalog.list_characters("hiragana"))
    assert {c.character for c in hiragana} == {"あ", "か"}


def test_grammar_in_lesson():
    w = seed_basic()
    g = w.grammar_point(w.lesson_a1_l1, "thể て")
    points = run(w.catalog.list_grammar_in_lesson(w.lesson_a1_l1.id))
    assert [p.id for p in points] == [g.id]
    assert run(w.catalog.get_grammar_point(g.id)).title == "thể て"


def test_public_full_catalog_returns_everything_over_pages():
    # Tải trước đầy đủ vào cache (§1.1): 1.050 từ vượt 2 trang 500 —
    # endpoint public phải trả đủ, không cắt ngắn; từ xóa mềm thì ẩn.
    w = seed_basic()
    lesson = w.lesson_a1_l1
    for i in range(1050):
        w.word(lesson, f"単語{i:04d}", f"たんご{i:04d}", "nghĩa")
    for title in ("thể て", "thể た", "thể ない"):
        w.grammar_point(lesson, title)
    deleted = w.word(lesson, "消えた", "きえた", "đã xóa")
    run(w.words_svc.soft_delete_word(word_id=deleted.id, is_admin=True))
    full = run(w.catalog.get_full_catalog())
    assert len(full.words) == 1050 + 2  # seed có あかるい + 高い
    assert "消えた" not in {x.written_form for x in full.words}
    assert len(full.courses) == 3
    assert len(full.lessons) == 4
    assert len(full.occurrences) == 4  # seed: あかるい × 3 + 高い × 1
    assert len(full.grammar_points) == 3
    assert {p.title for p in full.grammar_points} == {
        "thể て",
        "thể た",
        "thể ない",
    }


def test_sync_full_catalog_returns_everything_over_pages():
    # Đường đăng nhập (GET /sync/full) cũng phải trả đủ, không cắt
    # ngắn — cùng luật quét trang như public catalog.
    w = seed_basic()
    lesson = w.lesson_a1_l1
    for i in range(1050):
        w.word(lesson, f"単語{i:04d}", f"たんご{i:04d}", "nghĩa")
    full = run(w.sync.get_full_catalog(user_id=USER1))
    assert len(full.words) == 1050 + 2
    assert len(full.occurrences) == 4
    assert full.custom_words == [] and full.progress == []


# -- StudyState -----------------------------------------------------------


def test_save_and_get_state():
    w = seed_basic()
    state = run(
        w.study_state.save_state(
            USER1,
            "lesson:x",
            current_word_id=w.w_akarui.id,
            write_mode="guide",
            sound_on=True,
            sound_volume=0.8,
        )
    )
    assert state.scope_key == "lesson:x"
    assert state.current_word_id == w.w_akarui.id
    assert run(w.study_state.get_state(USER1, "lesson:x")).scope_key == (
        "lesson:x"
    )
    assert run(w.study_state.get_state(USER1, "lesson:khac")) is None
    assert w.session.commits == 1


def test_save_state_partial_update_keeps_other_fields():
    w = seed_basic()
    run(
        w.study_state.save_state(
            USER1,
            "lesson:x",
            current_word_id=w.w_akarui.id,
            write_mode="guide",
            sound_on=True,
        )
    )
    updated = run(
        w.study_state.save_state(USER1, "lesson:x", sound_on=False)
    )
    assert updated.current_word_id == w.w_akarui.id
    assert updated.write_mode == "guide"
    assert updated.sound_on is False


def test_save_state_explicit_none_clears_value():
    w = seed_basic()
    run(
        w.study_state.save_state(
            USER1, "lesson:x", current_word_id=w.w_akarui.id
        )
    )
    cleared = run(
        w.study_state.save_state(
            USER1, "lesson:x", current_word_id=None
        )
    )
    assert cleared.current_word_id is None


def test_save_state_validation():
    w = seed_basic()
    with pytest.raises(ValidationError):
        run(w.study_state.save_state(USER1, "lesson:x", write_mode="sai"))
    with pytest.raises(ValidationError):
        run(w.study_state.save_state(USER1, "lesson:x", sound_volume=1.5))
    with pytest.raises(ValidationError):
        run(w.study_state.save_state(USER1, "lesson:x", checkpoint="x"))


def test_reset_state():
    w = seed_basic()
    run(w.study_state.save_state(USER1, "lesson:x", write_mode="free"))
    run(w.study_state.reset_state(USER1, "lesson:x"))
    assert run(w.study_state.get_state(USER1, "lesson:x")) is None
    with pytest.raises(NotFoundError):
        run(w.study_state.reset_state(USER1, "lesson:x"))


# -- Sync -----------------------------------------------------------------


def test_delta_picks_changes_since_marker():
    w = seed_basic()
    since = utc(2026, 12, 3)
    # Từ mới sau mốc; từ cũ sửa sau mốc (edited_at mới).
    new_word = w.word(
        w.lesson_a1_l1, "ともだち", "ともだち", "bạn bè",
        created_at=utc(2026, 12, 5),
    )
    w.w_takai.edited_at = utc(2026, 12, 4)
    # Từ cũ không đổi (created 12/01, không edited) → không vào delta.
    # Tiến độ chấm sau mốc; trạng thái cập nhật sau mốc.
    w.progress_row(
        USER1, word=w.w_akarui, last_marked_at=utc(2026, 12, 6)
    )
    w.progress_row(
        USER1, word=w.w_takai, last_marked_at=utc(2026, 12, 1)
    )
    w.put_study_state(
        USER1, "lesson:x", updated_at=utc(2026, 12, 6)
    )
    w.put_study_state(
        USER1, "lesson:cu", updated_at=utc(2026, 12, 1)
    )
    delta = run(w.sync.get_delta(user_id=USER1, since=since))
    assert {x.id for x in delta.words} == {new_word.id, w.w_takai.id}
    assert {x.word_id for x in delta.progress} == {w.w_akarui.id}
    assert {s.scope_key for s in delta.study_states} == {"lesson:x"}
    # Khóa/bài luôn trả đủ (không có cột thời gian).
    assert len(delta.courses) == 3
    assert len(delta.lessons) == 4


def test_delta_reports_soft_deleted_ids():
    w = seed_basic()
    run(w.words_svc.soft_delete_word(word_id=w.w_takai.id, is_admin=True))
    custom = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn bè"
    )
    run(
        w.words_svc.soft_delete_custom_word(
            user_id=USER1, custom_word_id=custom.id
        )
    )
    delta = run(w.sync.get_delta(user_id=USER1, since=utc(2026, 12, 1)))
    assert w.w_takai.id in delta.deleted_word_ids
    assert custom.id in delta.deleted_custom_word_ids
    # Từ đã xóa mềm không nằm trong danh sách từ đổi.
    assert all(x.id != w.w_takai.id for x in delta.words)


def test_delta_requires_timezone_aware_since():
    from datetime import datetime

    w = seed_basic()
    with pytest.raises(ValidationError):
        run(
            w.sync.get_delta(user_id=USER1, since=datetime(2026, 12, 3))
        )


def test_full_catalog_only_own_data():
    w = seed_basic()
    w.custom_word(USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn")
    w.custom_word(USER2, w.lesson_a1_l1, "せんせい", "せんせい", "thầy")
    w.progress_row(USER1, word=w.w_akarui)
    w.progress_row(USER2, word=w.w_akarui)
    full = run(w.sync.get_full_catalog(user_id=USER1))
    assert len(full.courses) == 3
    assert len(full.words) == 2
    assert len(full.occurrences) == 4
    assert {c.written_form for c in full.custom_words} == {"ともだち"}
    assert len(full.progress) == 1
    assert full.progress[0].user_id == USER1
