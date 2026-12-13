"""Regression: link trùng Kho ở /add-words còn sau reload.

Chủ tịch báo 14/12: thêm từ trùng Kho tạo dòng link nhưng tải lại
trang thì biến mất. Nguyên nhân: link cùng bài (a1) và link chung
Admin không có dòng custom riêng, trong khi danh sách tải lại chỉ
đọc GET /custom-words. Link phải có dòng custom `word_id` bền của
chính người thêm để reload dựng lại; xóa link là xóa mềm dòng đó,
reload không hiện lại, thêm lại khôi phục đúng 1 dòng. Từ Kho,
occurrence và tiến độ giữ nguyên.
"""

from tests.world import USER1, run, seed_basic


def _create(w, lesson, *, is_admin=False):
    return run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=lesson.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="nghĩa tự tạo",
            is_admin=is_admin,
        )
    )


def _reload_rows(w):
    """Đường tải lại trang: list_custom_words (GET /custom-words)."""
    return run(w.words_svc.list_custom_words(USER1))


def test_same_lesson_link_survives_reload_delete_reload_readd():
    w = seed_basic()
    progress = w.progress_row(USER1, word=w.w_akarui, reps=5)
    occ_before = run(w.occurrences.list_by_word(w.w_akarui.id))

    linked = _create(w, w.lesson_a1_l1)
    assert linked.kind == "linked"
    assert linked.custom_word is not None
    assert linked.custom_word.word_id == w.w_akarui.id
    assert linked.custom_word.lesson_id == w.lesson_a1_l1.id

    # Reload: dòng link còn, đúng 1 dòng, không occurrence mới.
    rows = _reload_rows(w)
    assert [r.id for r in rows] == [linked.custom_word.id]
    assert run(w.occurrences.list_by_word(w.w_akarui.id)) == occ_before

    # Gửi lại (đồng bộ/lỗi mất phản hồi): vẫn đúng 1 dòng, cùng id.
    resent = _create(w, w.lesson_a1_l1)
    assert resent.kind == "linked"
    assert resent.custom_word.id == linked.custom_word.id
    assert len(_reload_rows(w)) == 1

    # Xóa link -> reload không hiện lại; Kho/occurrence/tiến độ giữ.
    run(
        w.words_svc.soft_delete_custom_word(
            user_id=USER1, custom_word_id=linked.custom_word.id
        )
    )
    assert _reload_rows(w) == []
    kho = run(w.words.get_by_id(w.w_akarui.id))
    assert kho is not None and not kho.is_deleted
    assert run(w.occurrences.list_by_word(w.w_akarui.id)) == occ_before
    kept = run(w.progress.get_by_user_word(USER1, w.w_akarui.id))
    assert kept.id == progress.id and kept.reps == 5

    # Thêm lại: khôi phục đúng dòng cũ, reload thấy 1 dòng link.
    again = _create(w, w.lesson_a1_l1)
    assert again.kind == "linked"
    assert again.custom_word.id == linked.custom_word.id
    assert [r.id for r in _reload_rows(w)] == [linked.custom_word.id]


def test_admin_shared_link_survives_reload_and_unlink_keeps_occurrence():
    """Admin thêm trùng Kho bài khác: occurrence chung như cũ, cộng
    dòng link bền của Admin để reload còn; xóa link chỉ gỡ dòng của
    Admin, occurrence chung + tiến độ giữ nguyên."""
    w = seed_basic()
    progress = w.progress_row(USER1, word=w.w_akarui, reps=2)

    linked = _create(w, w.lesson_a2_4_l1, is_admin=True)
    assert linked.kind == "linked"
    assert linked.occurrence is not None
    assert linked.occurrence.lesson_id == w.lesson_a2_4_l1.id
    assert linked.custom_word is not None
    assert linked.custom_word.word_id == w.w_akarui.id
    assert [r.id for r in _reload_rows(w)] == [linked.custom_word.id]

    run(
        w.words_svc.soft_delete_custom_word(
            user_id=USER1, custom_word_id=linked.custom_word.id
        )
    )
    assert _reload_rows(w) == []
    assert (
        run(
            w.occurrences.get_by_lesson_and_word(
                w.lesson_a2_4_l1.id, w.w_akarui.id
            )
        )
        is not None
    )
    kept = run(w.progress.get_by_user_word(USER1, w.w_akarui.id))
    assert kept.id == progress.id and kept.reps == 2
