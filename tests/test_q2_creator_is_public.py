"""Test Q2 cache server — creator_id + is_public cho 8 bảng Kho (V10).

Anh duyệt 11/12 00:32: migration thêm 2 cột + logic kiểm tra trùng
chỉ khớp dòng Kho công khai + catalog công khai loại dòng nháp.

Lưu ý: phần "giữ cơ chế link (không chèn occurrence)" CHƯA làm theo
lệnh đổi hướng — link chính là dòng word_occurrences nên giữ nguyên
phần chèn occurrence hiện tại; test link ở bài khác vẫn khẳng định
occurrence được chèn (test_create_duplicate_kho_other_lesson_becomes_link
trong test_words.py).
"""

import uuid

from app.models import Word
from tests.world import USER1, run, seed_basic, utc


def _draft_word(w, lesson, written_form, reading, *, edited_at=None):
    """Từ Kho nháp (is_public=false) — tạo trực tiếp qua store."""
    return w.put(
        Word(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            written_form=written_form,
            reading=reading,
            meaning="nghĩa nháp",
            created_at=utc(2026, 12, 1),
            edited_at=edited_at,
            is_public=False,
        )
    )


def _public_word(w, lesson, written_form, reading, *, edited_at=None):
    """Từ Kho công khai (is_public=true) — tạo trực tiếp qua store."""
    return w.put(
        Word(
            id=uuid.uuid4(),
            lesson_id=lesson.id,
            written_form=written_form,
            reading=reading,
            meaning="nghĩa công khai",
            created_at=utc(2026, 12, 1),
            edited_at=edited_at,
            is_public=True,
        )
    )


# -- Kiểm tra trùng chỉ khớp dòng Kho công khai --------------------------


def test_draft_kho_word_not_a_duplicate_other_lesson():
    # Từ Kho nháp ở bài khác → KHÔNG tính là trùng Kho → tạo mới
    # từ tự tạo như thường (không linked, không blocked).
    w = seed_basic()
    _draft_word(w, w.lesson_a1_l1, "あたらしい", "あたらしい")
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a2_4_l1.id,
            written_form="あたらしい",
            reading="あたらしい",
            meaning="mới",
        )
    )
    assert result.kind == "created"
    assert result.custom_word is not None


def test_draft_kho_word_not_a_duplicate_same_lesson():
    # Từ Kho nháp ở CÙNG bài → KHÔNG chặn (không blocked).
    w = seed_basic()
    _draft_word(w, w.lesson_a1_l1, "あたらしい", "あたらしい")
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l1.id,
            written_form="あたらしい",
            reading="あたらしい",
            meaning="mới",
        )
    )
    assert result.kind == "created"


def test_public_kho_word_still_a_duplicate_other_lesson():
    # Từ Kho công khai ở bài khác → vẫn linked như Đ16 (b) hiện hành.
    w = seed_basic()
    _public_word(w, w.lesson_a1_l1, "あたらしい", "あたらしい")
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a2_4_l1.id,
            written_form="あたらしい",
            reading="あたらしい",
            meaning="mới",
        )
    )
    assert result.kind == "linked"
    assert result.word is not None
    assert result.word.written_form == "あたらしい"


def test_public_kho_word_same_lesson_links():
    # Từ Kho công khai ở cùng bài, user thường → thành link
    # (Đ16 (a1) luật làm lại, anh duyệt 11/12 ~07:03).
    w = seed_basic()
    kho = _public_word(w, w.lesson_a1_l1, "あたらしい", "あたらしい")
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l1.id,
            written_form="あたらしい",
            reading="あたらしい",
            meaning="mới",
        )
    )
    assert result.kind == "linked"
    assert result.word.id == kho.id
    # Helper _public_word không tạo occurrence (chỉ ghi Word) nên
    # occurrence None ở đây là đặc tính của test, không phải luật.


def test_find_word_by_pair_ignores_draft():
    # Tra cứu theo cặp không tìm thấy từ Kho nháp.
    w = seed_basic()
    draft = _draft_word(w, w.lesson_a1_l1, "あたらしい", "あたらしい")
    assert run(w.catalog.find_word_by_pair("あたらしい", "あたらしい")) is None
    assert run(w.catalog.get_word(draft.id)) is None


def test_custom_duplicate_unchanged():
    # Trùng custom (Đ16 (a2)) không đổi hành vi: vẫn duplicate_custom.
    w = seed_basic()
    run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a1_l1.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn bè",
        )
    )
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a2_4_l1.id,
            written_form="ともだち",
            reading="ともだち",
            meaning="bạn",
        )
    )
    assert result.kind == "duplicate_custom"


# -- Catalog công khai loại dòng nháp ------------------------------------


def test_catalog_full_excludes_draft():
    w = seed_basic()
    draft = _draft_word(w, w.lesson_a1_l1, "あたらしい", "あたらしい")
    full = run(w.catalog.get_full_catalog())
    assert draft.id not in {row.id for row in full.words}
    # Từ công khai vẫn có.
    assert w.w_akarui.id in {row.id for row in full.words}
    assert full.versions is not None
    assert full.versions.words.count == 2


def test_catalog_versions_exclude_draft():
    # Sửa dòng nháp (edited_at mới hơn mọi dòng công khai) không làm
    # version nhích, COUNT không đổi.
    w = seed_basic()
    v0 = run(w.catalog.get_versions())
    assert v0.words.count == 2
    assert v0.words.version == utc(2026, 12, 1)
    _draft_word(
        w,
        w.lesson_a1_l1,
        "あたらしい",
        "あたらしい",
        edited_at=utc(2026, 12, 10),
    )
    v1 = run(w.catalog.get_versions())
    assert v1.words.count == 2
    assert v1.words.version == utc(2026, 12, 1)
    assert v1.words == v0.words


def test_catalog_delta_excludes_draft():
    # Từ nháp đổi sau mốc `since` vẫn không vào delta.
    w = seed_basic()
    _draft_word(
        w,
        w.lesson_a1_l1,
        "あたらしい",
        "あたらしい",
        edited_at=utc(2026, 12, 6),
    )
    delta = run(
        w.catalog.get_catalog_delta(since=utc(2026, 12, 5))
    )
    assert "あたらしい" not in {row.written_form for row in delta.words}
    # Từ công khai đổi sau mốc vẫn vào delta.
    w.w_takai.edited_at = utc(2026, 12, 6)
    delta2 = run(
        w.catalog.get_catalog_delta(since=utc(2026, 12, 5))
    )
    assert w.w_takai.id in {row.id for row in delta2.words}


def test_sync_full_excludes_draft():
    w = seed_basic()
    draft = _draft_word(w, w.lesson_a1_l1, "あたらしい", "あたらしい")
    full = run(w.sync.get_full_catalog(user_id=USER1))
    assert draft.id not in {row.id for row in full.words}
    assert full.versions is not None
    assert full.versions.words.count == 2


def test_list_words_in_lesson_excludes_draft():
    w = seed_basic()
    draft = _draft_word(w, w.lesson_a1_l1, "あたらしい", "あたらしい")
    rows = run(w.catalog.list_words_in_lesson(w.lesson_a1_l1.id))
    assert draft.id not in {row.id for row in rows}
    assert w.w_akarui.id in {row.id for row in rows}
