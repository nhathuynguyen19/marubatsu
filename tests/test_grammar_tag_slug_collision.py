"""Admin ngữ pháp: hai tag khác tên nhưng trùng slug.

Exact-sequence: Admin tạo/sửa điểm ngữ pháp với tags ["A B", "A-B"]
(slug cả hai đều "a-b", cột grammar_tags.slug unique). Trước sửa
repository lookup or_(name, slug) trả cùng một tag hai lần rồi add
hai GrammarPointTag cùng khóa chính -> IntegrityError/500, hỏng cả
mutation. Sau sửa chỉ giữ tag đầu tiên cho mỗi slug, điểm vẫn tạo/sửa
được; tag khác slug giữ nguyên.
"""

from __future__ import annotations

from tests.world import run, seed_basic


def _create(w, title, **fields):
    return run(
        w.catalog.create_grammar_point(
            lesson_id=w.lesson_a1_l1.id,
            title=title,
            pattern=title,
            usage="dùng",
            examples=[],
            **fields,
        )
    )


def test_create_grammar_tags_same_slug_keep_first_only():
    w = seed_basic()

    point = _create(
        w, "điểm trùng slug", tags=["A B", "A-B", "khác"]
    )

    assert sorted(point.tags) == ["A B", "khác"]


def test_update_grammar_tags_vietnamese_slug_collision():
    w = seed_basic()
    point = _create(w, "điểm chính", tags=["gốc"])

    # "ngữ pháp" -> slug "ng-ph-p"; "ng-ph-p" cũng vậy.
    updated = run(
        w.catalog.update_grammar_point(
            point.id, tags=["ngữ pháp", "ng-ph-p", "V-て"]
        )
    )

    assert sorted(updated.tags) == ["V-て", "ngữ pháp"]


def test_grammar_tags_distinct_slugs_kept_and_case_deduped():
    w = seed_basic()

    point = _create(
        w, "điểm tag thường", tags=["Yêu cầu", "yêu cầu", "V-て"]
    )

    assert sorted(point.tags) == ["V-て", "Yêu cầu"]
