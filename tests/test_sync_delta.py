"""Test cache-delta (anh duyệt 10/12 15:48) — version timestamp-max
+ delta Kho, dùng fake (World), không chạm DB thật.

Quy tắc thứ tự test (bài học 10/12): file này xếp sau
tests/test_integration_postgres.py theo tên, và chỉ import qua
tests.world (không import app.main / app.config ở cấp module).
"""

import pytest

from app.services.catalog_versions import EPOCH
from app.services.errors import ValidationError
from app.services.hard_delete_tombstones import clear_hard_deleted
from tests.world import USER1, World, run, seed_basic, utc
from datetime import datetime, timedelta, timezone

from app.models import Word, WordOccurrence


def test_empty_db_versions_are_epoch():
    world = World()
    versions = run(world.sync.get_versions())
    assert versions.catalog_version == EPOCH
    for group in (
        versions.courses,
        versions.lessons,
        versions.words,
        versions.occurrences,
        versions.grammar_points,
        versions.kanji,
        versions.foundations,
        versions.written_characters,
    ):
        assert group.version == EPOCH
        assert group.count == 0
    # CatalogService dùng chung logic tính version.
    assert run(world.catalog.get_versions()) == versions


def test_seed_versions():
    w = seed_basic()
    versions = run(w.sync.get_versions())
    # Khóa/bài seed chưa có edited_at → epoch; từ có created_at
    # 2026-12-01 nên words và occurrences (gồm mốc từ chủ) lấy mốc đó.
    assert versions.courses.version == EPOCH
    assert versions.courses.count == 3
    assert versions.lessons.version == EPOCH
    assert versions.lessons.count == 4
    assert versions.words.version == utc(2026, 12, 1)
    assert versions.words.count == 2
    assert versions.occurrences.version == utc(2026, 12, 1)
    assert versions.occurrences.count == 4
    assert versions.grammar_points.version == EPOCH
    assert versions.grammar_points.count == 0
    # V11 (Q8): seed_basic chưa seed kanji/foundations → epoch/0.
    assert versions.kanji.version == EPOCH
    assert versions.kanji.count == 0
    assert versions.foundations.version == EPOCH
    assert versions.foundations.count == 0
    # V12 (khuyến nghị (ii)): seed_basic chưa seed written_characters
    # → epoch/0.
    assert versions.written_characters.version == EPOCH
    assert versions.written_characters.count == 0
    assert versions.catalog_version == utc(2026, 12, 1)


def test_written_characters_versions_move_with_edited_at():
    """V12 (khuyến nghị (ii)): chèn 1 ký tự viết có edited_at thì
    version nhóm written_characters nhích đúng mốc, count = 1, và
    catalog_version lấy max của 8 nhóm."""
    from app.models import WrittenCharacter

    w = World()
    ts_char = utc(2026, 12, 11)
    w.put(
        WrittenCharacter(
            character="水",
            character_type="kanji",
            stroke_data={"p": [], "m": [[]]},
            edited_at=ts_char,
        )
    )
    versions = run(w.sync.get_versions())
    assert versions.written_characters.version == ts_char
    assert versions.written_characters.count == 1
    # catalog_version = max 8 nhóm = mốc ký tự mới nhất.
    assert versions.catalog_version == ts_char
    # CatalogService dùng chung logic tính version.
    assert run(w.catalog.get_versions()) == versions


def test_written_characters_version_stays_epoch_without_edited_at():
    """V12 (khuyến nghị (ii)): ký tự viết chưa có edited_at (NULL)
    thì version nhóm vẫn epoch — giống quy ước nhóm rỗng hiện có
    (None → epoch), nhưng count vẫn đếm dòng visible."""
    from app.models import WrittenCharacter

    w = World()
    w.put(
        WrittenCharacter(
            character="水",
            character_type="kanji",
            stroke_data={"p": [], "m": [[]]},
        )
    )
    versions = run(w.sync.get_versions())
    assert versions.written_characters.version == EPOCH
    assert versions.written_characters.count == 1


def test_kanji_and_foundations_versions_move_with_edited_at():
    """V11 (Q8): chèn 1 dòng kanji/foundation có edited_at thì
    version nhóm đó nhích đúng mốc, count = 1, và catalog_version
    lấy max của 7 nhóm; nhóm còn lại vẫn epoch/0."""
    from app.models import GrammarFoundation, Kanji

    w = World()
    ts_kanji = utc(2026, 12, 11)
    ts_found = utc(2026, 12, 10)
    w.put(
        Kanji(
            character="水",
            on_reading="スイ",
            kun_reading="みず",
            meaning="water",
            han_viet="Thủy",
            edited_at=ts_kanji,
        )
    )
    w.put(
        GrammarFoundation(
            topic="nhóm động từ",
            content="Động từ kết thúc bằng -u.",
            example="買う",
            edited_at=ts_found,
        )
    )
    versions = run(w.sync.get_versions())
    assert versions.kanji.version == ts_kanji
    assert versions.kanji.count == 1
    assert versions.foundations.version == ts_found
    assert versions.foundations.count == 1
    # catalog_version = max 7 nhóm = mốc kanji mới nhất.
    assert versions.catalog_version == ts_kanji
    # CatalogService dùng chung logic tính version.
    assert run(w.catalog.get_versions()) == versions


def test_kanji_version_stays_epoch_without_edited_at():
    """V11 (Q8): dòng kanji chưa có edited_at (NULL) thì version
    nhóm vẫn epoch — giống quy ước nhóm rỗng hiện có (None → epoch),
    nhưng count vẫn đếm dòng visible."""
    from app.models import Kanji

    w = World()
    w.put(Kanji(character="水", meaning="water"))
    versions = run(w.sync.get_versions())
    assert versions.kanji.version == EPOCH
    assert versions.kanji.count == 1


def test_editing_one_word_moves_words_and_occurrences_versions():
    w = seed_basic()
    before = run(w.sync.get_versions())
    run(
        w.words_svc.update_kho_word(
            word_id=w.w_takai.id,
            written_form="高い",
            reading="たかい",
            meaning="cao, đắt",
            is_admin=True,
        )
    )
    after = run(w.sync.get_versions())
    assert after.words.version > before.words.version
    assert after.words.count == before.words.count
    assert after.courses == before.courses
    assert after.lessons == before.lessons
    # Occurrences gồm mốc sửa của từ chủ để client nhận lại quan hệ.
    assert after.occurrences.version == after.words.version
    assert after.occurrences.count == before.occurrences.count
    assert after.grammar_points == before.grammar_points
    assert after.catalog_version == after.words.version


def test_soft_delete_word_moves_words_version_and_lists_deleted_id():
    """Xóa mềm từ Kho: version nhóm words PHẢI nhích — MAX tính cả
    dòng đã xóa mềm (đã đóng dấu edited_at lúc xóa) để client kiểm
    version thấy đổi mà gọi delta lấy deleted_word_ids. Trước khi
    sửa `_version_stats`, MAX chỉ tính trên dòng visible nên xóa
    mềm xong version vẫn đứng yên ở mốc cũ (đã kiểm chứng)."""
    w = seed_basic()
    before = run(w.sync.get_versions())
    run(w.words_svc.soft_delete_word(word_id=w.w_takai.id, is_admin=True))
    after = run(w.sync.get_versions())
    assert after.words.version > before.words.version
    assert after.words.count == before.words.count - 1
    assert after.courses == before.courses
    assert after.lessons == before.lessons
    # Occurrence của từ xóa mềm bị loại khỏi count nhưng version nhích
    # theo mốc xóa của từ chủ để delta gửi danh sách đã loại.
    assert after.occurrences.version == after.words.version
    assert after.occurrences.count == before.occurrences.count - 1
    assert after.grammar_points == before.grammar_points
    delta = run(w.sync.get_delta(user_id=USER1, since=utc(2026, 12, 3)))
    assert w.w_takai.id in delta.deleted_word_ids
    assert w.w_takai.id not in {x.id for x in delta.words}


def test_hard_delete_word_appears_in_delta_via_tombstone():
    """Q3 (anh duyệt 11/12): xóa hẳn từ Kho → delta (since trước lúc
    xóa) có id trong `deleted_word_ids` như xóa mềm — nhờ tombstone
    RAM. Trước Q3, xóa hẳn không để lại tín hiệu delta (version
    không nhích, delta không có id) nên client không biết từ đã mất."""
    w = seed_basic()
    run(
        w.words_svc.delete_word_from_kho(
            word_id=w.w_takai.id, is_admin=True
        )
    )
    delta = run(w.sync.get_delta(user_id=USER1, since=utc(2026, 12, 3)))
    assert w.w_takai.id in delta.deleted_word_ids
    assert w.w_takai.id not in {x.id for x in delta.words}
    # Occurrences của từ đã xóa hẳn không còn — delta trả đủ
    # occurrences còn lại (vì deleted_word_ids khác rỗng).
    assert w.w_takai.id not in {o.word_id for o in delta.occurrences}
    assert len(delta.occurrences) == 3
    # Đường công khai GET /catalog/delta dùng chung logic — cũng thấy.
    public = run(w.catalog.get_catalog_delta(since=utc(2026, 12, 3)))
    assert w.w_takai.id in public.deleted_word_ids


def test_hard_delete_word_decreases_count_but_not_version():
    """Q3 (a): xóa hẳn từ Kho → `count` nhóm words giảm đúng 1 (lưới
    cuối cho client đối chiếu `count` rồi tải lại full khi lệch).
    Version nhóm words KHÔNG nhích — không còn dòng để đóng dấu
    (lỗ hổng đã biết); tombstone + `count` là 2 cách khắc phục.
    `count` nhóm occurrences cũng giảm 1 (occurrence của từ bị xóa
    theo cascade), version occurrences không đổi (chưa có edited_at)."""
    w = seed_basic()
    before = run(w.sync.get_versions())
    run(
        w.words_svc.delete_word_from_kho(
            word_id=w.w_takai.id, is_admin=True
        )
    )
    after = run(w.sync.get_versions())
    assert after.words.count == before.words.count - 1
    assert after.words.version == before.words.version
    assert after.courses == before.courses
    assert after.lessons == before.lessons
    assert after.occurrences.count == before.occurrences.count - 1
    assert after.occurrences.version == before.occurrences.version
    assert after.grammar_points == before.grammar_points


def test_delta_since_after_hard_delete_excludes_tombstone():
    """Tombstone chỉ trả id xóa từ mốc trở đi: delta với `since` sau
    lúc xóa thì KHÔNG còn id trong `deleted_word_ids` (client đã
    đồng bộ qua thời điểm xóa)."""
    w = seed_basic()
    run(
        w.words_svc.delete_word_from_kho(
            word_id=w.w_takai.id, is_admin=True
        )
    )
    since = datetime.now(timezone.utc) + timedelta(seconds=1)
    delta = run(w.sync.get_delta(user_id=USER1, since=since))
    assert w.w_takai.id not in delta.deleted_word_ids


def test_soft_delete_does_not_depend_on_tombstone():
    """Xóa mềm vẫn đi đường DB cũ (không qua tombstone RAM): xóa mềm
    xong, xóa sạch tombstone thì delta vẫn có id trong
    `deleted_word_ids` — chứng minh 2 đường độc lập."""
    w = seed_basic()
    run(w.words_svc.soft_delete_word(word_id=w.w_takai.id, is_admin=True))
    clear_hard_deleted()
    delta = run(w.sync.get_delta(user_id=USER1, since=utc(2026, 12, 3)))
    assert w.w_takai.id in delta.deleted_word_ids


def test_election_no_links_left_hard_delete_appears_in_delta():
    """Q3: bầu cử hết link (Đ5 luật 3) → xóa hẳn từ → tombstone RAM
    cũng ghi id (cùng phễu `_hard_delete_word_rows` với DELETE)."""
    w = seed_basic()
    result = run(
        w.words_svc.remove_origin_occurrence(
            word_id=w.w_takai.id, is_admin=True
        )
    )
    assert result.kind == "deleted"
    delta = run(w.sync.get_delta(user_id=USER1, since=utc(2026, 12, 3)))
    assert w.w_takai.id in delta.deleted_word_ids


def test_add_word_increases_count_by_one():
    """Q3 (a): thêm từ Kho mới → `count` nhóm words tăng đúng 1 và
    delta có từ mới — `count` trong `versions` đúng để client đối
    chiếu phát hiện xóa hẳn (xóa hẳn làm `count` giảm)."""
    w = seed_basic()
    before = run(w.sync.get_versions())
    w.word(
        w.lesson_a1_l2,
        "あたらしい",
        "あたらしい",
        "mới",
        created_at=datetime.now(timezone.utc),
    )
    after = run(w.sync.get_versions())
    assert after.words.count == before.words.count + 1
    delta = run(w.sync.get_delta(user_id=USER1, since=utc(2026, 12, 3)))
    assert "あたらしい" in {x.written_form for x in delta.words}


def test_restore_word_moves_words_version_and_returns_word_in_delta():
    """Khôi phục từ Kho đã xóa mềm: đóng dấu edited_at lúc khôi
    phục nên version nhóm words nhích, từ trở lại trong delta."""
    w = seed_basic()
    before = run(w.sync.get_versions())
    run(w.words_svc.soft_delete_word(word_id=w.w_takai.id, is_admin=True))
    run(w.words_svc.restore_word(word_id=w.w_takai.id, is_admin=True))
    after = run(w.sync.get_versions())
    assert after.words.version > before.words.version
    assert after.words.count == before.words.count
    delta = run(w.sync.get_delta(user_id=USER1, since=utc(2026, 12, 3)))
    assert w.w_takai.id in {x.id for x in delta.words}
    assert w.w_takai.id not in delta.deleted_word_ids


def test_linking_custom_word_to_kho_other_lesson_keeps_occurrences_version():
    """Tạo từ tự tạo trùng Kho ở bài khác → thành link (A: user
    không chèn occurrence) → version + count nhóm occurrences
    KHÔNG đổi, delta không trả occurrences."""
    w = seed_basic()
    before = run(w.sync.get_versions())
    result = run(
        w.words_svc.create_custom_word(
            user_id=USER1,
            lesson_id=w.lesson_a2_3_l1.id,
            written_form="高い",
            reading="たかい",
            meaning="cao",
        )
    )
    assert result.kind == "linked"
    after = run(w.sync.get_versions())
    assert after.occurrences.version == before.occurrences.version
    assert after.occurrences.count == before.occurrences.count
    assert after.words == before.words
    delta = run(w.sync.get_delta(user_id=USER1, since=utc(2026, 12, 3)))
    assert delta.occurrences == []






def test_delta_returns_full_occurrences_when_occurrence_changes():
    w = seed_basic()
    # Thêm từ Kho mới + occurrence mới (đóng dấu edited_at=now như
    # service đóng dấu khi tạo occurrence — phương thức tạo từ Kho
    # của Admin chưa có trên dev nên chèn qua repo để kiểm luật delta).
    new_word = Word(
        lesson_id=w.lesson_a1_l1.id,
        written_form="ともだち",
        reading="ともだち",
        meaning="bạn bè",
    )
    run(w.words.add(new_word))
    run(
        w.occurrences.add(
            WordOccurrence(
                lesson_id=w.lesson_a1_l1.id,
                word_id=new_word.id,
                edited_at=datetime.now(timezone.utc),
            )
        )
    )
    delta = run(w.sync.get_delta(user_id=USER1, since=utc(2026, 12, 3)))
    assert len(delta.occurrences) == 5  # seed 4 + mới 1
    # Mốc sau mọi thay đổi, không có từ nào trong delta → không trả
    # occurrences (tránh over-fetch).
    quiet = run(w.sync.get_delta(user_id=USER1, since=utc(2027, 1, 1)))
    assert quiet.words == []
    assert quiet.occurrences == []


def test_courses_lessons_filtered_by_edited_at():
    w = seed_basic()
    old = utc(2026, 11, 1)
    new = utc(2026, 12, 5)
    for course in (w.course_a1_1, w.course_a2_3, w.course_a2_4):
        course.edited_at = old
    for lesson in (
        w.lesson_a1_l1,
        w.lesson_a1_l2,
        w.lesson_a2_3_l1,
        w.lesson_a2_4_l1,
    ):
        lesson.edited_at = old
    w.lesson_a2_4_l1.edited_at = new
    delta = run(w.sync.get_delta(user_id=USER1, since=utc(2026, 12, 3)))
    assert delta.courses == []
    assert [x.id for x in delta.lessons] == [w.lesson_a2_4_l1.id]
    # Dòng chưa có edited_at (NULL) thì vẫn đưa vào — không chứng
    # minh được là chưa đổi (luật an toàn, giữ test cũ đi qua).
    w.lesson_a1_l1.edited_at = None
    delta2 = run(w.sync.get_delta(user_id=USER1, since=utc(2026, 12, 3)))
    assert {x.id for x in delta2.lessons} == {
        w.lesson_a2_4_l1.id,
        w.lesson_a1_l1.id,
    }


def test_catalog_delta_has_no_user_data():
    w = seed_basic()
    w.custom_word(USER1, w.lesson_a1_l1, "ともだち", "ともだち", "bạn")
    w.progress_row(USER1, word=w.w_akarui)
    delta = run(w.catalog.get_catalog_delta(since=utc(2026, 12, 1)))
    # Dataclass CatalogDelta không có trường dữ liệu user nào.
    assert not hasattr(delta, "custom_words")
    assert not hasattr(delta, "progress")
    assert not hasattr(delta, "study_states")
    assert delta.versions is not None
    assert delta.versions.catalog_version == utc(2026, 12, 1)


def test_full_and_delta_have_versions():
    w = seed_basic()
    full = run(w.sync.get_full_catalog(user_id=USER1))
    assert full.versions is not None
    assert full.versions.words.count == 2
    assert full.versions.catalog_version == utc(2026, 12, 1)
    delta = run(w.sync.get_delta(user_id=USER1, since=utc(2026, 12, 1)))
    assert delta.versions is not None
    assert delta.versions == full.versions
    public = run(w.catalog.get_full_catalog())
    assert public.versions is not None
    assert public.versions == full.versions
    # last_sync phải là catalog_version, không phải now.
    assert delta.versions.catalog_version <= delta.now


def test_physical_occurrence_delete_bumps_word_version():
    w = seed_basic()
    before = run(w.sync.get_versions())
    result = run(
        w.words_svc.remove_origin_occurrence(
            word_id=w.w_akarui.id, is_admin=True
        )
    )
    assert result.kind == "elected"
    assert result.new_lesson_id == w.lesson_a1_l2.id
    after = run(w.sync.get_versions())
    assert after.words.version > before.words.version
    assert after.occurrences.count == 3  # gốc bị xóa vật lý
    # Delta bắt được từ chủ (đã bump edited_at) + trả đủ occurrences
    # để client merge đúng (không có tombstone cho dòng đã xóa).
    delta = run(w.sync.get_delta(user_id=USER1, since=utc(2026, 12, 3)))
    assert {x.id for x in delta.words} == {w.w_akarui.id}
    assert len(delta.occurrences) == 3


def test_catalog_delta_requires_timezone_aware_since():
    w = seed_basic()
    with pytest.raises(ValidationError):
        run(w.catalog.get_catalog_delta(since=datetime(2026, 12, 3)))
