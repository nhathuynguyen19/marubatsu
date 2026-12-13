"""Regression: /add-words nút xóa link tới Kho (Chủ tịch 14/12).

Mọi dòng link đều có nút xóa link. Chỉ gỡ link của người dùng:
- Link riêng (A, custom có word_id): xóa mềm dòng custom; từ Kho,
  occurrence và tiến độ trên từ Kho giữ nguyên; tải lại danh sách
  (list_custom_words) không còn dòng; thêm lại cùng cặp thì khôi phục
  đúng 1 dòng link, không bản sao (đồng bộ/gửi lại idempotent).
- Link (a1) cùng bài: có dòng custom `word_id` bền của người thêm
  (sửa 14/12 link biến mất sau reload); xóa link xóa mềm dòng đó,
  reload không hiện lại, thêm lại khôi phục đúng 1 dòng, không
  occurrence mới, tiến độ giữ nguyên.
- FE: nút xóa link luôn hiện, modal nói rõ chỉ gỡ link, đường link
  không custom không gọi soft-delete.
"""

from pathlib import Path

from tests.world import USER1, run, seed_basic

ROOT = Path(__file__).resolve().parents[1]
SRC = (
    ROOT / "frontend/src/content/add-words/index.html"
).read_text(encoding="utf-8")


def _create(w, lesson, meaning="nghĩa tự tạo"):
    return run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=lesson.id,
            written_form="あかるい",
            reading="あかるい",
            meaning=meaning,
        )
    )


def test_unlink_private_link_keeps_kho_and_progress_then_readd():
    """Thêm link riêng → xóa link → tải lại trống → thêm lại 1 dòng."""
    w = seed_basic()
    progress = w.progress_row(USER1, word=w.w_akarui, reps=7)
    occ_before = run(w.occurrences.list_by_word(w.w_akarui.id))

    linked = _create(w, w.lesson_a2_4_l1)
    assert linked.kind == "linked"
    assert linked.custom_word.word_id == w.w_akarui.id

    # Xóa link = xóa mềm dòng custom của chính user (đường FE gọi).
    run(
        w.words_svc.soft_delete_custom_word(
            user_id=USER1, custom_word_id=linked.custom_word.id
        )
    )
    # Tải lại danh sách: không còn dòng link.
    assert run(w.custom_words.list_by_user(USER1)) == []
    # Từ Kho + occurrence + tiến độ giữ nguyên.
    kho = run(w.words.get_by_id(w.w_akarui.id))
    assert kho is not None and not kho.is_deleted
    assert run(w.occurrences.list_by_word(w.w_akarui.id)) == occ_before
    kept = run(w.progress.get_by_user_word(USER1, w.w_akarui.id))
    assert kept.id == progress.id and kept.reps == 7

    # Thêm lại cùng cặp (đồng bộ/gửi lại): khôi phục đúng 1 dòng link.
    again = _create(w, w.lesson_a2_4_l1)
    assert again.kind == "linked"
    assert again.custom_word.id == linked.custom_word.id
    rows = run(w.custom_words.list_by_user(USER1))
    assert len(rows) == 1 and rows[0].word_id == w.w_akarui.id
    kept = run(w.progress.get_by_user_word(USER1, w.w_akarui.id))
    assert kept.id == progress.id and kept.reps == 7


def test_same_lesson_link_persists_and_unlinks():
    """Link (a1) cùng bài: dòng custom bền để reload còn; xóa link
    rồi reload trống, thêm lại khôi phục 1 dòng, không bản sao."""
    w = seed_basic()
    progress = w.progress_row(USER1, word=w.w_akarui, reps=3)
    occ_before = run(w.occurrences.list_by_word(w.w_akarui.id))

    linked = _create(w, w.lesson_a1_l1)
    assert linked.kind == "linked"
    assert linked.custom_word is not None
    assert linked.custom_word.word_id == w.w_akarui.id
    assert [r.id for r in run(w.custom_words.list_by_user(USER1))] == [
        linked.custom_word.id
    ]
    assert run(w.occurrences.list_by_word(w.w_akarui.id)) == occ_before

    # Xóa link (xóa mềm dòng bền) -> reload trống; thêm lại khôi
    # phục đúng dòng cũ, tiến độ giữ nguyên.
    run(
        w.words_svc.soft_delete_custom_word(
            user_id=USER1, custom_word_id=linked.custom_word.id
        )
    )
    assert run(w.custom_words.list_by_user(USER1)) == []
    again = _create(w, w.lesson_a1_l1)
    assert again.kind == "linked"
    assert again.custom_word.id == linked.custom_word.id
    assert len(run(w.custom_words.list_by_user(USER1))) == 1
    assert run(w.occurrences.list_by_word(w.w_akarui.id)) == occ_before
    kept = run(w.progress.get_by_user_word(USER1, w.w_akarui.id))
    assert kept.id == progress.id and kept.reps == 3


def test_frontend_unlink_contract():
    # Mọi dòng link đều có nút xóa link (kể cả không customId).
    assert "makeDeleteButton(row, true);" in SRC
    assert "if (customId) makeDeleteButton(row);" not in SRC
    assert "row-unlink" in SRC
    assert "Xóa link tới từ Kho" in SRC
    # Modal nói rõ chỉ gỡ link, Kho + tiến độ giữ nguyên.
    assert "Xóa link này?" in SRC
    assert "Chỉ gỡ link của bạn tới từ Kho — từ Kho và tiến độ học giữ nguyên." in SRC
    assert "Có, xóa link" in SRC
    # Dòng link cũ không customId: dự phòng gỡ trên máy, không API.
    assert "row.dataset.linkOnly = '1';" in SRC
    assert "if (isLink && !customId)" in SRC
    unlink_block = SRC[
        SRC.index("if (isLink && !customId)"):SRC.index("var spans = row.querySelectorAll('span');", SRC.index("if (isLink && !customId)"))
    ]
    assert "apiWithBusyRetry" not in unlink_block
    assert "soft-delete" not in unlink_block
    # Link riêng vẫn đi đường xóa mềm custom như cũ.
    assert "'/custom-words/' + customId + '/soft-delete'" in SRC
