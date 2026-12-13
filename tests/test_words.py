"""Test WordService — Đ4-a, Đ5, Đ16, Đ17, Đ18, Đ22, Đ23."""

import uuid

import pytest

from app.services.errors import (
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from tests.world import USER1, USER2, run, seed_basic, utc


# -- Tạo từ tự tạo: không trùng ----------------------------------------


def test_create_custom_word_ok():
    w = seed_basic()
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l1.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn bè",
        )
    )
    assert result.kind == "created"
    assert result.custom_word is not None
    assert result.custom_word.written_form == "ともだち"
    assert w.session.commits == 1


def test_create_empty_form_rejected():
    w = seed_basic()
    with pytest.raises(ValidationError):
        run(
            w.words_svc.create_custom_word(
                user_id=USER1,
                lesson_id=w.lesson_a1_l1.id,
                written_form="  ",
                reading="x",
            )
        )


def test_create_missing_lesson_not_found():
    w = seed_basic()
    with pytest.raises(NotFoundError):
        run(
            w.words_svc.create_custom_word(
                user_id=USER1,
                lesson_id=uuid.uuid4(),
                written_form="ともだち",
                reading="ともだち",
            )
        )


# -- Trùng Kho ----------------------------------------------------------


def test_create_duplicate_kho_other_lesson_becomes_link():
    # Đ16 (b) + (A) điểm 5: user trùng Kho ở bài khác → link RIÊNG:
    # giữ dòng custom, đặt word_id trỏ từ Kho, KHÔNG chèn occurrence;
    # nghĩa lấy từ Kho (Đ17).
    w = seed_basic()
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a2_4_l1.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="nghĩa tự tạo sẽ bị bỏ",
        )
    )
    assert result.kind == "linked"
    assert result.word.id == w.w_akarui.id
    assert result.occurrence is None  # (A): user không chèn occurrence
    assert result.custom_word is not None
    assert result.custom_word.word_id == w.w_akarui.id
    assert result.custom_word.lesson_id == w.lesson_a2_4_l1.id
    # Dòng custom được GIỮ làm link riêng; nghĩa riêng giữ nguyên
    # trên dòng (FE hiện nghĩa Kho theo Đ17, tra cache theo word_id).
    assert run(w.custom_words.list_by_user(USER1)) == [
        result.custom_word
    ]
    assert result.custom_word.meaning == "nghĩa tự tạo sẽ bị bỏ"
    assert result.word.meaning == "sáng, tươi sáng"


def test_create_duplicate_kho_other_lesson_idempotent():
    w = seed_basic()
    first = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a2_4_l1.id,
            written_form="あかるい",
            reading="あかるい",
        )
    )
    second = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a2_4_l1.id,
            written_form="あかるい",
            reading="あかるい",
        )
    )
    assert first.kind == second.kind == "linked"
    assert first.custom_word.id == second.custom_word.id
    assert first.custom_word.word_id == w.w_akarui.id
    assert first.occurrence is None and second.occurrence is None
    assert len(run(w.custom_words.list_by_user(USER1))) == 1


def test_create_kho_other_lesson_converts_existing_custom():
    # Đ16 (b) + (A) điểm 5 + Đ4-a: đã có từ tự tạo trùng cặp mà thêm
    # lại khi Kho đã có ở bài khác → từ tự tạo GIỮ LẠI thành link
    # riêng (đặt word_id, gộp tiến độ sang từ Kho), KHÔNG chèn
    # occurrence, không để vừa custom vừa link.
    w = seed_basic()
    created = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l2.id,
            written_form="さくら",
            reading="さくら",
            meaning="hoa anh đào",
        )
    )
    assert created.kind == "created"
    custom_progress = w.progress_row(
        USER1,
        custom_word=created.custom_word,
        mastery_level="half",
        reps=2,
        difficulty=6.5,
        stability=1.2,
        ever_known=False,
    )
    kho = w.word(
        w.lesson_a1_l1, "さくら", "さくら", "cây anh đào"
    )
    linked = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l2.id,
            written_form="さくら",
            reading="さくら",
            meaning="hoa anh đào",
        )
    )
    assert linked.kind == "linked"
    assert linked.word.id == kho.id
    assert linked.occurrence is None
    moved = run(w.progress.get_by_user_word(USER1, kho.id))
    assert moved.id == custom_progress.id
    assert moved.custom_word_id is None
    kept = run(
        w.custom_words.get_by_user_pair(USER1, "さくら", "さくら")
    )
    assert kept is not None
    assert kept.id == created.custom_word.id
    assert kept.word_id == kho.id
    assert kept.meaning == "hoa anh đào"  # nghĩa riêng giữ nguyên (FE hiện nghĩa Kho theo Đ17)
    assert (
        run(
            w.occurrences.get_by_lesson_and_word(
                w.lesson_a1_l2.id, kho.id
            )
        )
        is None
    )


def test_create_kho_other_lesson_user_private_link_keeps_custom():
    # (A) điểm 5: từ tự tạo ở bài A, thêm lại ở bài B khi Kho ở bài C
    # → user thành link RIÊNG: dòng custom giữ lại (đặt word_id),
    # KHÔNG chèn occurrence ở bài nào, tiến độ gộp 1 mối sang Kho.
    w = seed_basic()
    created = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a2_3_l1.id,
            written_form="ほん",
            reading="ほん",
            meaning="sách",
        )
    )
    assert created.kind == "created"
    w.progress_row(
        USER1,
        custom_word=created.custom_word,
        mastery_level="known",
        reps=1,
    )
    kho = w.word(w.lesson_a1_l1, "ほん", "ほん", "quyển sách")
    linked = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l2.id,
            written_form="ほん",
            reading="ほん",
            meaning="sách",
        )
    )
    assert linked.kind == "linked"
    assert linked.word.id == kho.id
    assert linked.occurrence is None
    assert linked.custom_word.id == created.custom_word.id
    assert linked.custom_word.word_id == kho.id
    assert (
        run(
            w.occurrences.get_by_lesson_and_word(
                w.lesson_a1_l2.id, kho.id
            )
        )
        is None
    )  # không chèn occurrence ở bài đang tạo
    assert (
        run(
            w.occurrences.get_by_lesson_and_word(
                w.lesson_a2_3_l1.id, kho.id
            )
        )
        is None
    )  # không chèn occurrence ở bài của từ cũ
    assert (
        run(w.progress.get_by_user_word(USER1, kho.id)) is not None
    )
    kept = run(w.custom_words.get_by_user_pair(USER1, "ほん", "ほん"))
    assert kept is not None
    assert kept.word_id == kho.id


def test_create_duplicate_kho_other_lesson_admin_becomes_shared_link():
    # (A) điểm 5: ADMIN trùng Kho ở bài khác → link CHUNG như cũ:
    # chèn occurrence (ai cũng thấy) + dòng link bền của Admin để
    # /add-words reload còn thấy (14/12).
    w = seed_basic()
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a2_4_l1.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="nghĩa tự tạo sẽ bị bỏ",
            is_admin=True,
        )
    )
    assert result.kind == "linked"
    assert result.word.id == w.w_akarui.id
    assert result.occurrence is not None
    assert result.occurrence.lesson_id == w.lesson_a2_4_l1.id
    rows = run(w.custom_words.list_by_user(USER1))
    assert len(rows) == 1 and rows[0].word_id == w.w_akarui.id


def test_create_kho_other_lesson_admin_converts_existing_custom():
    # (A) điểm 5: ADMIN thêm lại ở bài khác khi đã có từ tự tạo trùng
    # cặp → chuyển thành link CHUNG: chèn occurrence ở cả bài của từ
    # cũ lẫn bài đang tạo, gộp tiến độ Đ4-a, dòng custom thành dòng
    # link bền (word_id) để reload còn thấy.
    w = seed_basic()
    created = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a2_3_l1.id,
            written_form="ほん",
            reading="ほん",
            meaning="sách",
        )
    )
    assert created.kind == "created"
    w.progress_row(
        USER1,
        custom_word=created.custom_word,
        mastery_level="known",
        reps=1,
    )
    kho = w.word(w.lesson_a1_l1, "ほん", "ほん", "quyển sách")
    linked = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l2.id,
            written_form="ほん",
            reading="ほん",
            meaning="sách",
            is_admin=True,
        )
    )
    assert linked.kind == "linked"
    assert linked.word.id == kho.id
    assert linked.occurrence.lesson_id == w.lesson_a1_l2.id
    assert (
        run(
            w.occurrences.get_by_lesson_and_word(
                w.lesson_a2_3_l1.id, kho.id
            )
        )
        is not None
    )
    moved = run(w.progress.get_by_user_word(USER1, kho.id))
    assert moved is not None
    assert moved.custom_word_id is None
    kept_row = run(w.custom_words.get_by_user_pair(USER1, "ほん", "ほん"))
    assert kept_row is not None
    assert kept_row.id == created.custom_word.id
    assert kept_row.word_id == kho.id


def test_create_duplicate_kho_other_lesson_restores_soft_deleted_as_link():
    # (A) điểm 5: user thêm lại ở bài khác mà từ tự tạo cùng cặp đang
    # xóa mềm → khôi phục dòng cũ thành link riêng (đặt word_id),
    # KHÔNG chèn dòng mới (UNIQUE cấm), không chèn occurrence.
    w = seed_basic()
    created = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l2.id,
            written_form="さくら",
            reading="さくら",
            meaning="hoa anh đào",
        )
    )
    assert created.kind == "created"
    run(
        w.words_svc.soft_delete_custom_word(
            user_id=USER1, custom_word_id=created.custom_word.id
        )
    )
    kho = w.word(w.lesson_a1_l1, "さくら", "さくら", "cây anh đào")
    linked = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l2.id,
            written_form="さくら",
            reading="さくら",
            meaning="hoa anh đào",
        )
    )
    assert linked.kind == "linked"
    assert linked.word.id == kho.id
    assert linked.occurrence is None
    assert linked.custom_word.id == created.custom_word.id
    assert linked.custom_word.word_id == kho.id
    assert linked.custom_word.meaning == "hoa anh đào"
    assert len(run(w.custom_words.list_by_user(USER1))) == 1


def test_create_same_pair_after_soft_delete_restores():
    # Đ23: xóa mềm từ tự tạo rồi thêm lại cùng cặp → khôi phục dòng
    # cũ (giữ tiến độ), không chèn dòng mới (UNIQUE cấm).
    w = seed_basic()
    created = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l2.id,
            written_form="かぜ",
            reading="かぜ",
            meaning="gió",
        )
    )
    assert created.kind == "created"
    w.progress_row(
        USER1,
        custom_word=created.custom_word,
        mastery_level="known",
        reps=1,
    )
    run(
        w.words_svc.soft_delete_custom_word(
            user_id=USER1, custom_word_id=created.custom_word.id
        )
    )
    revived = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l2.id,
            written_form="かぜ",
            reading="かぜ",
            meaning="cảm lạnh",
        )
    )
    assert revived.kind == "restored"
    assert revived.custom_word.id == created.custom_word.id
    assert revived.custom_word.meaning == "cảm lạnh"
    kept = run(
        w.progress.get_by_user_custom_word(
            USER1, created.custom_word.id
        )
    )
    assert kept is not None and kept.mastery_level == "known"


def test_create_duplicate_kho_same_lesson_links_for_user():
    # Đ16 (a1) luật làm lại (anh duyệt 11/12 ~07:03): trùng Kho cùng
    # bài, user thường → thành link ngay + dòng link bền để reload còn;
    # dùng lại occurrence đã có sẵn trong bài (không chèn mới).
    w = seed_basic()
    before = run(w.occurrences.list_by_word(w.w_akarui.id))
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l1.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="sáng",
        )
    )
    assert result.kind == "linked"
    assert result.word.id == w.w_akarui.id
    assert result.occurrence.id == w.occ_origin.id
    rows = run(w.custom_words.list_by_user(USER1))
    assert len(rows) == 1 and rows[0].word_id == w.w_akarui.id
    after = run(w.occurrences.list_by_word(w.w_akarui.id))
    assert [o.id for o in after] == [o.id for o in before]


def test_create_duplicate_kho_same_lesson_admin_links():
    # Đ16 (a1) luật làm lại: admin trùng Kho cùng bài → thành link
    # như user; nghĩa Kho giữ nguyên (không sửa thẳng từ Kho trong
    # luồng Bổ sung — sửa Kho chỉ ở trang quản lý).
    w = seed_basic()
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l1.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="nghĩa mới của admin",
            is_admin=True,
        )
    )
    assert result.kind == "linked"
    assert result.word.id == w.w_akarui.id
    assert result.word.meaning == "sáng, tươi sáng"
    assert result.occurrence.id == w.occ_origin.id
    rows = run(w.custom_words.list_by_user(USER1))
    assert len(rows) == 1 and rows[0].word_id == w.w_akarui.id


def test_create_duplicate_kho_same_lesson_links_converts_other_lesson_custom():
    # (a1) thêm mới: user đã có từ tự tạo trùng cặp ở bài khác → từ
    # đó chuyển thành link luôn (không để vừa custom vừa link); link
    # trong bài đang tạo dùng occurrence đã có sẵn (không chèn mới).
    w = seed_basic()
    created = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a2_4_l1.id,
            written_form="ほん",
            reading="ほん",
            meaning="sách",
        )
    )
    assert created.kind == "created"
    w.progress_row(
        USER1,
        custom_word=created.custom_word,
        mastery_level="half",
        reps=1,
    )
    kho = w.word(w.lesson_a1_l2, "ほん", "ほん", "quyển sách")
    occ_here = w.occurrence(w.lesson_a1_l2, kho)
    before = run(w.occurrences.list_by_lesson(w.lesson_a1_l2.id))
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l2.id,
            written_form="ほん",
            reading="ほん",
            meaning="sách",
        )
    )
    assert result.kind == "linked"
    assert result.word.id == kho.id
    assert result.occurrence.id == occ_here.id
    # Từ tự tạo cũ ở bài khác đã thành link: dòng custom thành dòng
    # link bền, tiến độ gộp sang từ Kho; occurrence ở bài cũ xuất
    # hiện (link ở bài đó) — occurrence ở bài đang tạo không tăng.
    kept = run(w.custom_words.get_by_id(created.custom_word.id))
    assert kept is not None and kept.word_id == kho.id
    merged = run(w.progress.get_by_user_word(USER1, kho.id))
    assert merged is not None and merged.mastery_level == "half"
    assert merged.reps == 1
    assert run(
        w.progress.get_by_user_custom_word(USER1, created.custom_word.id)
    ) is None
    assert (
        run(
            w.occurrences.get_by_lesson_and_word(
                w.lesson_a2_4_l1.id, kho.id
            )
        )
        is not None
    )
    after = run(w.occurrences.list_by_lesson(w.lesson_a1_l2.id))
    assert [o.id for o in after] == [o.id for o in before]


def test_create_duplicate_kho_same_lesson_admin_links_converts_other_lesson_custom():
    # (a1) thêm mới, admin: như user — từ tự tạo trùng cặp ở bài
    # khác chuyển thành link; link trong bài đang tạo dùng occurrence
    # đã có sẵn.
    w = seed_basic()
    created = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a2_4_l1.id,
            written_form="ほん",
            reading="ほん",
            meaning="sách",
        )
    )
    assert created.kind == "created"
    w.progress_row(
        USER1,
        custom_word=created.custom_word,
        mastery_level="half",
        reps=1,
    )
    kho = w.word(w.lesson_a1_l2, "ほん", "ほん", "quyển sách")
    occ_here = w.occurrence(w.lesson_a1_l2, kho)
    before = run(w.occurrences.list_by_lesson(w.lesson_a1_l2.id))
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l2.id,
            written_form="ほん",
            reading="ほん",
            meaning="sách",
            is_admin=True,
        )
    )
    assert result.kind == "linked"
    assert result.word.id == kho.id
    assert result.occurrence.id == occ_here.id
    kept = run(w.custom_words.get_by_id(created.custom_word.id))
    assert kept is not None and kept.word_id == kho.id
    merged = run(w.progress.get_by_user_word(USER1, kho.id))
    assert merged is not None and merged.mastery_level == "half"
    assert merged.reps == 1
    assert run(
        w.progress.get_by_user_custom_word(USER1, created.custom_word.id)
    ) is None
    assert (
        run(
            w.occurrences.get_by_lesson_and_word(
                w.lesson_a2_4_l1.id, kho.id
            )
        )
        is not None
    )
    after = run(w.occurrences.list_by_lesson(w.lesson_a1_l2.id))
    assert [o.id for o in after] == [o.id for o in before]


# -- Trùng custom của chính user (Đ16) ----------------------------------


def test_create_duplicate_custom_reports_before_saving():
    w = seed_basic()
    old = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn cũ"
    )
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l2.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn mới",
        )
    )
    assert result.kind == "duplicate_custom"
    assert result.duplicate.old_custom_word.id == old.id
    assert result.duplicate.new_meaning == "bạn mới"
    # Chưa lưu gì — vẫn chỉ 1 dòng custom.
    assert len(run(w.custom_words.list_by_user(USER1))) == 1


def test_duplicate_custom_choice_keep():
    w = seed_basic()
    old = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn cũ"
    )
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l2.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn mới",
            custom_duplicate_choice="keep",
        )
    )
    assert result.kind == "kept_custom"
    assert result.custom_word.id == old.id
    assert result.custom_word.meaning == "bạn cũ"
    assert result.custom_word.lesson_id == w.lesson_a1_l1.id


def test_duplicate_custom_choice_replace_takes_new_meaning():
    w = seed_basic()
    old = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn cũ"
    )
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l2.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn mới",
            custom_duplicate_choice="replace",
        )
    )
    assert result.kind == "replaced_custom"
    assert result.custom_word.id == old.id
    assert result.custom_word.meaning == "bạn mới"
    # Bài giữ nguyên bài cũ.
    assert result.custom_word.lesson_id == w.lesson_a1_l1.id


def test_duplicate_custom_replace_meaning_choice_old():
    w = seed_basic()
    old = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn cũ"
    )
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l2.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn mới",
            custom_duplicate_choice="replace",
            meaning_choice="old",
        )
    )
    assert result.kind == "replaced_custom"
    assert result.custom_word.meaning == "bạn cũ"


# -- Trùng custom cùng bài: chặn phẳng (Đ16 điểm 1, anh duyệt 11/12) ---


def test_create_duplicate_custom_same_lesson_blocked():
    w = seed_basic()
    old = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn cũ"
    )
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l1.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn mới",
        )
    )
    assert result.kind == "blocked"
    assert result.custom_word.id == old.id
    # Không lưu gì — vẫn chỉ 1 dòng custom, dòng cũ giữ nguyên.
    assert len(run(w.custom_words.list_by_user(USER1))) == 1
    kept = run(w.custom_words.get_by_id(old.id))
    assert kept.meaning == "bạn cũ"


def test_create_duplicate_custom_same_lesson_blocked_even_with_choice():
    # Đường lách: gọi API trực tiếp kèm lựa chọn replace vẫn bị chặn.
    w = seed_basic()
    old = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn cũ"
    )
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l1.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn mới",
            custom_duplicate_choice="replace",
        )
    )
    assert result.kind == "blocked"
    assert result.custom_word.id == old.id
    kept = run(w.custom_words.get_by_id(old.id))
    assert kept.meaning == "bạn cũ"
    assert len(run(w.custom_words.list_by_user(USER1))) == 1


def test_update_duplicate_custom_same_lesson_blocked_keeps_old():
    w = seed_basic()
    old = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn cũ"
    )
    mine = w.custom_word(
        USER1, w.lesson_a1_l1, "なかま", "なかま", "đồng đội"
    )
    result = run(
        w.words_svc.update_custom_word(
            user_id=USER1,
            custom_word_id=mine.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn mới",
        )
    )
    assert result.kind == "blocked"
    assert result.custom_word.id == old.id
    # Từ đang sửa giữ nguyên, không đổi gì.
    kept = run(w.custom_words.get_by_id(mine.id))
    assert kept.written_form == "なかま"
    assert kept.meaning == "đồng đội"


# -- Luồng sửa chọn "lấy mới" trùng custom khác bài (Đ16 điểm 3) ------


def test_update_duplicate_custom_replace_deletes_edited_word():
    # Sửa từ ở bài khác sang trùng cặp → lấy mới: từ khác cập nhật
    # nghĩa, từ đang sửa bị xóa hẳn.
    w = seed_basic()
    other = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn cũ"
    )
    existing = w.custom_word(
        USER1, w.lesson_a1_l2, "なまえ", "なまえ", "tên"
    )
    result = run(
        w.words_svc.update_custom_word(
            user_id=USER1,
            custom_word_id=existing.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn mới",
            custom_duplicate_choice="replace",
        )
    )
    assert result.kind == "replaced_custom"
    assert result.custom_word.id == other.id
    assert result.custom_word.meaning == "bạn mới"
    assert run(w.custom_words.get_by_id(existing.id)) is None
    assert len(run(w.custom_words.list_by_user(USER1))) == 1


def test_update_duplicate_custom_replace_merges_progress_to_other():
    # Từ khác chưa có tiến độ → lấy nguyên dòng của từ đang sửa.
    w = seed_basic()
    other = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn cũ"
    )
    existing = w.custom_word(
        USER1, w.lesson_a1_l2, "なまえ", "なまえ", "tên"
    )
    existing_progress = w.progress_row(
        USER1,
        custom_word=existing,
        mastery_level="half",
        reps=2,
        difficulty=6.5,
        stability=1.2,
        ever_known=False,
    )
    run(
        w.words_svc.update_custom_word(
            user_id=USER1,
            custom_word_id=existing.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn mới",
            custom_duplicate_choice="replace",
        )
    )
    moved = run(w.progress.get_by_user_custom_word(USER1, other.id))
    assert moved.id == existing_progress.id
    assert (moved.mastery_level, moved.reps) == ("half", 2)
    assert (moved.difficulty, moved.stability) == (6.5, 1.2)
    assert moved.ever_known is False
    assert (
        run(w.progress.get_by_user_custom_word(USER1, existing.id))
        is None
    )


def test_update_duplicate_custom_replace_keeps_other_progress():
    # Từ khác đã có tiến độ → giữ nguyên, dòng của từ đang sửa bị xóa.
    w = seed_basic()
    other = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn cũ"
    )
    existing = w.custom_word(
        USER1, w.lesson_a1_l2, "なまえ", "なまえ", "tên"
    )
    other_progress = w.progress_row(
        USER1, custom_word=other, mastery_level="known", reps=4
    )
    w.progress_row(
        USER1, custom_word=existing, mastery_level="half", reps=1,
        ever_known=False,
    )
    run(
        w.words_svc.update_custom_word(
            user_id=USER1,
            custom_word_id=existing.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn mới",
            custom_duplicate_choice="replace",
        )
    )
    kept = run(w.progress.get_by_user_custom_word(USER1, other.id))
    assert kept.id == other_progress.id
    assert (kept.mastery_level, kept.reps) == ("known", 4)
    assert (
        run(w.progress.get_by_user_custom_word(USER1, existing.id))
        is None
    )


def test_update_duplicate_custom_replace_repoints_study_state():
    # Vị trí/checkpoint đang trỏ từ đang sửa → trỏ sang từ khác.
    w = seed_basic()
    other = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn cũ"
    )
    existing = w.custom_word(
        USER1, w.lesson_a1_l2, "なまえ", "なまえ", "tên"
    )
    w.put_study_state(
        USER1,
        "lesson:x",
        current_word_id=existing.id,
        checkpoint={"id": str(existing.id), "course": "A1-1"},
    )
    run(
        w.words_svc.update_custom_word(
            user_id=USER1,
            custom_word_id=existing.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn mới",
            custom_duplicate_choice="replace",
        )
    )
    state = run(w.study_states.get_by_user_scope(USER1, "lesson:x"))
    assert state.current_word_id == other.id
    assert state.checkpoint["id"] == str(other.id)


def test_update_duplicate_custom_replace_meaning_old_still_deletes():
    # meaning_choice="old": nghĩa từ khác giữ nguyên nhưng từ đang
    # sửa vẫn bị xóa + tiến độ vẫn gộp.
    w = seed_basic()
    other = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn cũ"
    )
    existing = w.custom_word(
        USER1, w.lesson_a1_l2, "なまえ", "なまえ", "tên"
    )
    existing_progress = w.progress_row(
        USER1, custom_word=existing, mastery_level="half", reps=2
    )
    result = run(
        w.words_svc.update_custom_word(
            user_id=USER1,
            custom_word_id=existing.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn mới",
            custom_duplicate_choice="replace",
            meaning_choice="old",
        )
    )
    assert result.kind == "replaced_custom"
    assert result.custom_word.meaning == "bạn cũ"
    assert run(w.custom_words.get_by_id(existing.id)) is None
    moved = run(w.progress.get_by_user_custom_word(USER1, other.id))
    assert moved.id == existing_progress.id


def test_same_pair_different_user_is_not_duplicate():
    w = seed_basic()
    w.custom_word(USER2, w.lesson_a1_l1, "ともだち", "ともだち", "bạn")
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l1.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn bè",
        )
    )
    assert result.kind == "created"


# -- Sửa từ tự tạo -------------------------------------------------------


def test_update_custom_word_ok_lesson_unchanged():
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn cũ"
    )
    result = run(
        w.words_svc.update_custom_word(
            user_id=USER1,
            custom_word_id=custom.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn mới",
        )
    )
    assert result.kind == "updated"
    assert result.custom_word.meaning == "bạn mới"
    assert result.custom_word.lesson_id == w.lesson_a1_l1.id


def test_update_custom_word_to_kho_other_lesson_becomes_link():
    # (A) điểm 5: user sửa từ tự tạo sang cặp trùng Kho ở bài khác →
    # dòng custom GIỮ LẠI thành link riêng (đặt word_id), KHÔNG chèn
    # occurrence; nghĩa lấy từ Kho (Đ17).
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a2_4_l1, "ともだち", "ともだち", "bạn bè"
    )
    result = run(
        w.words_svc.update_custom_word(
            user_id=USER1,
            custom_word_id=custom.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="sáng",
        )
    )
    assert result.kind == "linked"
    assert result.word.id == w.w_akarui.id
    assert result.occurrence is None
    # Dòng custom giữ lại, thành link riêng.
    kept = run(w.custom_words.get_by_id(custom.id))
    assert kept is not None
    assert kept.word_id == w.w_akarui.id
    assert kept.meaning == "sáng"  # nghĩa riêng giữ nguyên (FE hiện nghĩa Kho theo Đ17)
    occ = run(
        w.occurrences.get_by_lesson_and_word(
            w.lesson_a2_4_l1.id, w.w_akarui.id
        )
    )
    assert occ is None


def test_update_custom_word_to_kho_other_lesson_admin_becomes_link():
    # (A) điểm 5: ADMIN sửa từ tự tạo sang cặp trùng Kho ở bài khác →
    # thành link CHUNG: chèn occurrence, dòng custom thành link bền.
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a2_4_l1, "ともだち", "ともだち", "bạn bè"
    )
    result = run(
        w.words_svc.update_custom_word(
            user_id=USER1,
            custom_word_id=custom.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="sáng",
            is_admin=True,
        )
    )
    assert result.kind == "linked"
    assert result.word.id == w.w_akarui.id
    kept = run(w.custom_words.get_by_id(custom.id))
    assert kept is not None and kept.word_id == w.w_akarui.id
    occ = run(
        w.occurrences.get_by_lesson_and_word(
            w.lesson_a2_4_l1.id, w.w_akarui.id
        )
    )
    assert occ is not None


def test_update_custom_word_to_kho_same_lesson_links_for_user():
    # Đ16 (a1) luật làm lại, luồng sửa: user sửa từ sang trùng Kho
    # cùng bài → thành link (gộp tiến độ Đ4-a, trỏ lại state, dòng
    # custom thành link bền); occurrence đã có sẵn, không chèn mới.
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn bè"
    )
    custom_progress = w.progress_row(
        USER1, custom_word=custom, mastery_level="half", reps=2,
    )
    w.put_study_state(
        USER1,
        "lesson:x",
        current_word_id=custom.id,
        checkpoint={"id": str(custom.id), "course": "A1-1", "lesson": "L1"},
    )
    before = run(w.occurrences.list_by_word(w.w_akarui.id))
    result = run(
        w.words_svc.update_custom_word(
            user_id=USER1,
            custom_word_id=custom.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="sáng",
        )
    )
    assert result.kind == "linked"
    assert result.word.id == w.w_akarui.id
    assert result.occurrence.id == w.occ_origin.id
    kept = run(w.custom_words.get_by_id(custom.id))
    assert kept is not None and kept.word_id == w.w_akarui.id
    moved = run(w.progress.get_by_user_word(USER1, w.w_akarui.id))
    assert moved is not None and moved.id == custom_progress.id
    assert (moved.mastery_level, moved.reps) == ("half", 2)
    assert moved.word_id == w.w_akarui.id
    assert moved.custom_word_id is None
    state = run(w.study_states.get_by_user_scope(USER1, "lesson:x"))
    assert state.current_word_id == w.w_akarui.id
    assert state.checkpoint["id"] == str(w.w_akarui.id)
    after = run(w.occurrences.list_by_word(w.w_akarui.id))
    assert [o.id for o in after] == [o.id for o in before]



def test_update_linked_custom_word_rejected():
    # (A) điểm 5: dòng link là CHỈ ĐỌC — PATCH dòng đã có word_id thì
    # từ chối (sửa cặp sẽ phá vỡ bất biến "cặp của dòng link khớp cặp
    # từ Kho").
    w = seed_basic()
    linked = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a2_4_l1.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="sáng",
        )
    )
    assert linked.kind == "linked"
    assert linked.custom_word.word_id == w.w_akarui.id
    with pytest.raises(ValidationError, match="không sửa được"):
        run(
            w.words_svc.update_custom_word(
                user_id=USER1,
                custom_word_id=linked.custom_word.id,
                written_form="あかるい",
                reading="あかるい",
                meaning="nghĩa khác",
            )
        )
    # Dòng link giữ nguyên, không đổi gì.
    kept = run(w.custom_words.get_by_id(linked.custom_word.id))
    assert kept.meaning == "sáng"
    assert kept.word_id == w.w_akarui.id


def test_soft_delete_linked_custom_word():
    # (A) điểm 5: xóa link KHÔNG đổi gì — soft-delete dòng link chạy
    # như dòng custom thường (chủ sở hữu mới được xóa; từ Kho không
    # bị đụng, không mất occurrence nào vì link riêng không có).
    w = seed_basic()
    linked = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a2_4_l1.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="sáng",
        )
    )
    assert linked.kind == "linked"
    run(
        w.words_svc.soft_delete_custom_word(
            user_id=USER1, custom_word_id=linked.custom_word.id
        )
    )
    deleted = run(
        w.custom_words.get_by_id(
            linked.custom_word.id, include_deleted=True
        )
    )
    assert deleted is not None and deleted.is_deleted is True
    assert deleted.word_id == w.w_akarui.id
    # Từ Kho còn nguyên.
    assert run(w.words.get_by_id(w.w_akarui.id)) is not None
    assert (
        run(
            w.occurrences.get_by_lesson_and_word(
                w.lesson_a2_4_l1.id, w.w_akarui.id
            )
        )
        is None
    )


def test_update_custom_word_to_kho_same_lesson_admin_links():
    # Đ16 (a1) luật làm lại, luồng sửa, admin: như user — sửa từ
    # sang trùng Kho cùng bài → thành link; nghĩa Kho giữ nguyên.
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn bè"
    )
    custom_progress = w.progress_row(
        USER1, custom_word=custom, mastery_level="half", reps=2,
    )
    w.put_study_state(
        USER1,
        "lesson:x",
        current_word_id=custom.id,
        checkpoint={"id": str(custom.id), "course": "A1-1", "lesson": "L1"},
    )
    before = run(w.occurrences.list_by_word(w.w_akarui.id))
    result = run(
        w.words_svc.update_custom_word(
            user_id=USER1,
            custom_word_id=custom.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="sáng",
            is_admin=True,
        )
    )
    assert result.kind == "linked"
    assert result.word.id == w.w_akarui.id
    assert result.word.meaning == "sáng, tươi sáng"
    assert result.occurrence.id == w.occ_origin.id
    kept = run(w.custom_words.get_by_id(custom.id))
    assert kept is not None and kept.word_id == w.w_akarui.id
    moved = run(w.progress.get_by_user_word(USER1, w.w_akarui.id))
    assert moved is not None and moved.id == custom_progress.id
    assert (moved.mastery_level, moved.reps) == ("half", 2)
    assert moved.word_id == w.w_akarui.id
    assert moved.custom_word_id is None
    state = run(w.study_states.get_by_user_scope(USER1, "lesson:x"))
    assert state.current_word_id == w.w_akarui.id
    assert state.checkpoint["id"] == str(w.w_akarui.id)
    after = run(w.occurrences.list_by_word(w.w_akarui.id))
    assert [o.id for o in after] == [o.id for o in before]


def test_update_custom_word_of_other_user_forbidden():
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn bè"
    )
    with pytest.raises(ForbiddenError):
        run(
            w.words_svc.update_custom_word(
                user_id=USER2,
                custom_word_id=custom.id,
                written_form="ともだち",
                reading="ともだち",
                meaning="x",
            )
        )


# -- Gộp tiến độ Đ4-a -----------------------------------------------------


def test_merge_progress_kho_keeps_its_own():
    # Kho đã có tiến độ → giữ nguyên, dòng custom bị xóa.
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a2_4_l1, "ともだち", "ともだち", "bạn bè"
    )
    kho_progress = w.progress_row(
        USER1, word=w.w_akarui, mastery_level="known", reps=4
    )
    w.progress_row(
        USER1, custom_word=custom, mastery_level="half", reps=1,
        ever_known=False,
    )
    result = run(
        w.words_svc.update_custom_word(
            user_id=USER1,
            custom_word_id=custom.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="sáng",
        )
    )
    assert result.kind == "linked"
    kept = run(w.progress.get_by_user_word(USER1, w.w_akarui.id))
    assert kept.id == kho_progress.id
    assert (kept.mastery_level, kept.reps) == ("known", 4)
    assert (
        run(w.progress.get_by_user_custom_word(USER1, custom.id)) is None
    )


def test_merge_progress_custom_taken_when_kho_has_none():
    # Kho chưa có dòng → lấy nguyên dòng của từ tự tạo (đổi khóa).
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a2_4_l1, "ともだち", "ともだち", "bạn bè"
    )
    custom_progress = w.progress_row(
        USER1, custom_word=custom, mastery_level="half", reps=2,
        difficulty=6.5, stability=1.2, ever_known=False,
    )
    result = run(
        w.words_svc.update_custom_word(
            user_id=USER1,
            custom_word_id=custom.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="sáng",
        )
    )
    assert result.kind == "linked"
    moved = run(w.progress.get_by_user_word(USER1, w.w_akarui.id))
    assert moved.id == custom_progress.id
    assert (moved.mastery_level, moved.reps) == ("half", 2)
    assert moved.word_id == w.w_akarui.id
    assert moved.custom_word_id is None


def test_study_state_repointed_on_link():
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a2_4_l1, "ともだち", "ともだち", "bạn bè"
    )
    w.put_study_state(
        USER1,
        "lesson:x",
        checkpoint={"id": str(custom.id), "course": "A2-4", "lesson": "L1"},
    )
    run(
        w.words_svc.update_custom_word(
            user_id=USER1,
            custom_word_id=custom.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="sáng",
        )
    )
    state = run(w.study_states.get_by_user_scope(USER1, "lesson:x"))
    assert state.checkpoint["id"] == str(w.w_akarui.id)


# -- Bầu cử Đ5 ------------------------------------------------------------


def test_election_picks_earliest_link_by_l2():
    # Gốc ở A1-1/L1; link còn lại ở A1-1/L2 (Rikai) và A2-3/L1.
    # Sớm nhất theo L2 là A1-1/L2 (cùng khóa A1-1, số bài 2 < khóa A2-3).
    w = seed_basic()
    w.progress_row(USER1, word=w.w_akarui, mastery_level="known", reps=3)
    result = run(
        w.words_svc.remove_origin_occurrence(
            word_id=w.w_akarui.id, is_admin=True
        )
    )
    assert result.kind == "elected"
    assert result.new_lesson_id == w.lesson_a1_l2.id
    word = run(w.words.get_by_id(w.w_akarui.id))
    assert word.id == w.w_akarui.id  # Giữ nguyên id.
    assert word.lesson_id == w.lesson_a1_l2.id
    # Tiến độ giữ nguyên theo id.
    assert run(w.progress.get_by_user_word(USER1, w.w_akarui.id)) is not None
    # Occurrence gốc đã gỡ.
    assert (
        run(
            w.occurrences.get_by_lesson_and_word(
                w.lesson_a1_l1.id, w.w_akarui.id
            )
        )
        is None
    )


def test_election_katsudoo_before_rikai_same_lesson_number():
    w = seed_basic()
    # Thêm link ở A2-4/L1 Katsudoo; gốc A1-1/L1; link A1-1/L2 Rikai.
    # Sau khi gỡ gốc, sớm nhất vẫn là A1-1/L2 (khóa A1-1 trước A2-4).
    result = run(
        w.words_svc.remove_origin_occurrence(
            word_id=w.w_akarui.id, is_admin=True
        )
    )
    assert result.new_lesson_id == w.lesson_a1_l2.id


def test_election_no_links_left_deletes_word_and_progress():
    w = seed_basic()
    w.progress_row(USER1, word=w.w_takai, mastery_level="known")
    result = run(
        w.words_svc.remove_origin_occurrence(
            word_id=w.w_takai.id,
            is_admin=True,
            confirm_progress_destruction=True,
        )
    )
    assert result.kind == "deleted"
    assert run(w.words.get_by_id(w.w_takai.id)) is None
    assert run(w.progress.get_by_user_word(USER1, w.w_takai.id)) is None


def test_remove_origin_requires_admin_and_existing_origin():
    w = seed_basic()
    with pytest.raises(ForbiddenError):
        run(
            w.words_svc.remove_origin_occurrence(
                word_id=w.w_akarui.id, is_admin=False
            )
        )
    with pytest.raises(NotFoundError):
        run(
            w.words_svc.remove_origin_occurrence(
                word_id=uuid.uuid4(), is_admin=True
            )
        )


# -- Xóa mềm / khôi phục / xóa hẳn (Đ22, Đ23) -----------------------------


def test_soft_delete_word_no_election():
    w = seed_basic()
    word = run(
        w.words_svc.soft_delete_word(word_id=w.w_akarui.id, is_admin=True)
    )
    assert word.is_deleted is True
    # Link giữ nguyên, lesson_id không đổi (Đ22).
    assert word.lesson_id == w.lesson_a1_l1.id
    assert (
        run(
            w.occurrences.get_by_lesson_and_word(
                w.lesson_a1_l2.id, w.w_akarui.id
            )
        )
        is not None
    )
    # Đọc thường không thấy từ đã xóa mềm.
    assert run(w.words.get_by_id(w.w_akarui.id)) is None


def test_soft_delete_word_requires_admin():
    w = seed_basic()
    with pytest.raises(ForbiddenError):
        run(w.words_svc.soft_delete_word(word_id=w.w_akarui.id))


def test_restore_word_returns_as_before_and_converts_latent():
    # Đ18: khôi phục từ gốc → từ tự tạo trùng cặp thành link ngay.
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a2_4_l1, "あかるい", "あかるい", "sáng (tự tạo)"
    )
    run(w.words_svc.soft_delete_word(word_id=w.w_akarui.id, is_admin=True))
    # Lúc từ gốc đang xóa mềm, custom tồn tại bình thường (không trùng).
    assert run(w.custom_words.get_by_id(custom.id)) is not None
    restored = run(
        w.words_svc.restore_word(word_id=w.w_akarui.id, is_admin=True)
    )
    assert restored.is_deleted is False
    assert restored.lesson_id == w.lesson_a1_l1.id
    # Custom đã thành link: dòng custom mất, occurrence mới ở A2-4/L1.
    assert run(w.custom_words.get_by_id(custom.id)) is None
    assert (
        run(
            w.occurrences.get_by_lesson_and_word(
                w.lesson_a2_4_l1.id, w.w_akarui.id
            )
        )
        is not None
    )


def test_delete_word_from_kho_no_election():
    w = seed_basic()
    w.progress_row(USER1, word=w.w_akarui, mastery_level="known")
    # Ma trận quan hệ: còn progress phải xác nhận phá hủy riêng.
    run(
        w.words_svc.delete_word_from_kho(
            word_id=w.w_akarui.id,
            is_admin=True,
            confirm_progress_destruction=True,
        )
    )
    assert run(w.words.get_by_id(w.w_akarui.id, include_deleted=True)) is None
    assert run(w.occurrences.list_by_word(w.w_akarui.id)) == []
    assert run(w.progress.get_by_user_word(USER1, w.w_akarui.id)) is None


def test_delete_word_from_kho_clears_current_word_id():
    # Phương án (b) — điểm lưu ý 2/4: từ đang là current_word_id của
    # user nào thì gỡ về NULL rồi mới xóa, không chặn, không lỗi FK.
    w = seed_basic()
    checkpoint = {"due": ["x"], "step": 2}
    w.put_study_state(
        USER1,
        "lesson:1",
        current_word_id=w.w_takai.id,
        checkpoint=dict(checkpoint),
    )
    w.put_study_state(
        USER2, "lesson:1", current_word_id=w.w_takai.id
    )
    w.put_study_state(
        USER1, "lesson:2", current_word_id=w.w_akarui.id
    )
    run(
        w.words_svc.delete_word_from_kho(
            word_id=w.w_takai.id, is_admin=True
        )
    )
    assert run(w.words.get_by_id(w.w_takai.id, include_deleted=True)) is None
    # Dòng state còn, chỉ current_word_id về None; checkpoint giữ nguyên.
    after1 = run(w.study_states.get_by_user_scope(USER1, "lesson:1"))
    assert after1 is not None
    assert after1.current_word_id is None
    assert after1.checkpoint == checkpoint
    after2 = run(w.study_states.get_by_user_scope(USER2, "lesson:1"))
    assert after2 is not None
    assert after2.current_word_id is None
    # State trỏ từ khác không động tới.
    other = run(w.study_states.get_by_user_scope(USER1, "lesson:2"))
    assert other is not None
    assert other.current_word_id == w.w_akarui.id


def test_delete_word_from_kho_clears_checkpoint_id():
    # Follow-up Đ25 (duyệt 09/12 ~14:48): gỡ luôn checkpoint["id"]
    # của các state đang trỏ từ bị xóa — giữ course/lesson.
    w = seed_basic()
    w.put_study_state(
        USER1,
        "lesson:1",
        current_word_id=w.w_takai.id,
        checkpoint={
            "id": str(w.w_takai.id),
            "course": "A2-3",
            "lesson": "L1",
        },
    )
    # Checkpoint NULL thì để yên.
    w.put_study_state(
        USER2, "lesson:1", current_word_id=w.w_takai.id, checkpoint=None
    )
    # Checkpoint không có khóa "id" thì để yên.
    w.put_study_state(
        USER2,
        "lesson:2",
        current_word_id=w.w_takai.id,
        checkpoint={"course": "A2-3", "lesson": "L2"},
    )
    # State trỏ từ khác không động tới.
    w.put_study_state(
        USER1,
        "lesson:2",
        current_word_id=w.w_akarui.id,
        checkpoint={
            "id": str(w.w_akarui.id),
            "course": "A2-3",
            "lesson": "L2",
        },
    )
    run(
        w.words_svc.delete_word_from_kho(
            word_id=w.w_takai.id, is_admin=True
        )
    )
    assert run(w.words.get_by_id(w.w_takai.id, include_deleted=True)) is None
    after1 = run(w.study_states.get_by_user_scope(USER1, "lesson:1"))
    assert after1 is not None
    assert after1.current_word_id is None
    assert after1.checkpoint == {"course": "A2-3", "lesson": "L1"}
    after2 = run(w.study_states.get_by_user_scope(USER2, "lesson:1"))
    assert after2 is not None
    assert after2.current_word_id is None
    assert after2.checkpoint is None
    after3 = run(w.study_states.get_by_user_scope(USER2, "lesson:2"))
    assert after3 is not None
    assert after3.current_word_id is None
    assert after3.checkpoint == {"course": "A2-3", "lesson": "L2"}
    other = run(w.study_states.get_by_user_scope(USER1, "lesson:2"))
    assert other is not None
    assert other.current_word_id == w.w_akarui.id
    assert other.checkpoint == {
        "id": str(w.w_akarui.id),
        "course": "A2-3",
        "lesson": "L2",
    }


def test_delete_word_from_kho_keeps_unrelated_current_word():
    # Từ không là current_word_id của ai: xóa bình thường, state của
    # người khác giữ nguyên.
    w = seed_basic()
    w.put_study_state(
        USER1, "lesson:1", current_word_id=w.w_akarui.id
    )
    run(
        w.words_svc.delete_word_from_kho(
            word_id=w.w_takai.id, is_admin=True
        )
    )
    assert run(w.words.get_by_id(w.w_takai.id, include_deleted=True)) is None
    state = run(w.study_states.get_by_user_scope(USER1, "lesson:1"))
    assert state is not None
    assert state.current_word_id == w.w_akarui.id


def test_election_no_links_left_clears_current_word_id():
    # Cùng phương án (b) qua đường remove_origin_occurrence: hết link
    # → xóa hẳn từ cũng gỡ current_word_id trước.
    w = seed_basic()
    w.put_study_state(
        USER1, "lesson:2", current_word_id=w.w_takai.id
    )
    result = run(
        w.words_svc.remove_origin_occurrence(
            word_id=w.w_takai.id, is_admin=True
        )
    )
    assert result.kind == "deleted"
    assert run(w.words.get_by_id(w.w_takai.id)) is None
    state = run(w.study_states.get_by_user_scope(USER1, "lesson:2"))
    assert state is not None
    assert state.current_word_id is None


def test_election_no_links_left_clears_checkpoint_id():
    # Cùng follow-up Đ25 qua đường remove_origin_occurrence: hết link
    # → xóa hẳn từ cũng gỡ checkpoint["id"], giữ course/lesson.
    w = seed_basic()
    w.put_study_state(
        USER1,
        "lesson:2",
        current_word_id=w.w_takai.id,
        checkpoint={
            "id": str(w.w_takai.id),
            "course": "A2-3",
            "lesson": "L2",
        },
    )
    result = run(
        w.words_svc.remove_origin_occurrence(
            word_id=w.w_takai.id, is_admin=True
        )
    )
    assert result.kind == "deleted"
    assert run(w.words.get_by_id(w.w_takai.id)) is None
    state = run(w.study_states.get_by_user_scope(USER1, "lesson:2"))
    assert state is not None
    assert state.current_word_id is None
    assert state.checkpoint == {"course": "A2-3", "lesson": "L2"}


def test_soft_delete_custom_word_keeps_progress():
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn bè"
    )
    w.progress_row(USER1, custom_word=custom, mastery_level="half")
    row = run(
        w.words_svc.soft_delete_custom_word(
            user_id=USER1, custom_word_id=custom.id
        )
    )
    assert row.is_deleted is True
    assert (
        run(w.progress.get_by_user_custom_word(USER1, custom.id)) is not None
    )
    # Khôi phục được.
    restored = run(
        w.words_svc.restore_custom_word(
            user_id=USER1, custom_word_id=custom.id
        )
    )
    assert restored.kind == "restored"
    assert restored.custom_word.is_deleted is False


def test_soft_delete_custom_word_of_other_user_forbidden():
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn bè"
    )
    with pytest.raises(ForbiddenError):
        run(
            w.words_svc.soft_delete_custom_word(
                user_id=USER2, custom_word_id=custom.id
            )
        )


def test_hard_delete_custom_word_removes_progress():
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn bè"
    )
    w.progress_row(USER1, custom_word=custom)
    run(
        w.words_svc.hard_delete_custom_word(
            user_id=USER1, custom_word_id=custom.id
        )
    )
    assert (
        run(w.custom_words.get_by_id(custom.id, include_deleted=True)) is None
    )
    assert (
        run(w.progress.get_by_user_custom_word(USER1, custom.id)) is None
    )


def test_restore_custom_word_becomes_link_when_kho_appeared():
    w = seed_basic()
    custom = w.custom_word(
        USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn bè"
    )
    run(
        w.words_svc.soft_delete_custom_word(
            user_id=USER1, custom_word_id=custom.id
        )
    )
    # Sau đó Kho thêm từ cùng cặp (khác bài).
    kho = w.word(w.lesson_a1_l2, "ともだち", "ともだち", "bạn bè (Kho)")
    result = run(
        w.words_svc.restore_custom_word(
            user_id=USER1, custom_word_id=custom.id
        )
    )
    assert result.kind == "linked"
    assert result.word.id == kho.id
    # (A) điểm 5: khôi phục là hành động của chính user → link RIÊNG:
    # dòng custom khôi phục lại (không xóa mềm nữa), đặt word_id.
    kept = run(w.custom_words.get_by_id(custom.id))
    assert kept is not None
    assert kept.is_deleted is False
    assert kept.word_id == kho.id
    assert kept.meaning == "bạn bè"  # nghĩa riêng giữ nguyên (FE hiện nghĩa Kho theo Đ17)
    assert (
        run(
            w.occurrences.get_by_lesson_and_word(
                w.lesson_a1_l1.id, kho.id
            )
        )
        is None
    )  # không chèn occurrence chung


# -- Admin sửa Kho + Đ18 --------------------------------------------------


def test_update_kho_word_requires_admin_and_no_collision():
    w = seed_basic()
    with pytest.raises(ForbiddenError):
        run(
            w.words_svc.update_kho_word(
                word_id=w.w_akarui.id,
                written_form="あかるい",
                reading="あかるい",
                meaning="x",
            )
        )
    with pytest.raises(ValidationError):
        run(
            w.words_svc.update_kho_word(
                word_id=w.w_akarui.id,
                written_form="高い",
                reading="たかい",
                meaning="x",
                is_admin=True,
            )
        )


def test_update_kho_word_converts_matching_customs():
    w = seed_basic()
    custom1 = w.custom_word(
        USER1, w.lesson_a2_4_l1, "あかるい", "あかるい", "sáng 1"
    )
    custom2 = w.custom_word(
        USER2, w.lesson_a2_4_l1, "あかるい", "あかるい", "sáng 2"
    )
    run(
        w.words_svc.update_kho_word(
            word_id=w.w_akarui.id,
            written_form="あかるい",
            reading="あかるい",
            meaning="sáng, tươi sáng (mới)",
            is_admin=True,
        )
    )
    assert run(w.custom_words.get_by_id(custom1.id)) is None
    assert run(w.custom_words.get_by_id(custom2.id)) is None
    assert (
        run(
            w.occurrences.get_by_lesson_and_word(
                w.lesson_a2_4_l1.id, w.w_akarui.id
            )
        )
        is not None
    )


def test_convert_matching_kho_word_direct():
    w = seed_basic()
    custom1 = w.custom_word(
        USER1, w.lesson_a2_4_l1, "あかるい", "あかるい", "sáng 1"
    )
    custom2 = w.custom_word(
        USER2, w.lesson_a2_4_l1, "あかるい", "あかるい", "sáng 2"
    )
    results = run(
        w.words_svc.convert_custom_words_matching_kho_word(
            word_id=w.w_akarui.id, is_admin=True
        )
    )
    assert len(results) == 2
    assert all(r.kind == "linked" for r in results)
    assert run(w.custom_words.get_by_id(custom1.id)) is None
    assert run(w.custom_words.get_by_id(custom2.id)) is None


def test_course_order_key():
    from app.services.words import course_order_key

    assert course_order_key("A2-9") < course_order_key("A2-10")
    assert course_order_key("A1-2") < course_order_key("A2-1")
    assert course_order_key("A2-3") < course_order_key("zzz")
