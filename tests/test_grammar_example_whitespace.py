"""Admin ngữ pháp ví dụ/url khoảng trắng.

Exact-sequence: tạo điểm với examples_list reading/meaning_vi
toàn khoảng trắng + thừa khoảng trắng hai đầu, url/source_url
khoảng trắng; sửa điểm đang tốt. sentence_jp đã strip và ví dụ
câu trống bị bỏ ở repository, nhưng reading/meaning_vi ghi
nguyên văn thành chuỗi trắng (thấy như có cách đọc/nghĩa nhưng
trắng), url trắng thành link hỏng. Sau sửa phải strip hai đầu,
trống thành None, khoảng trắng bên trong giữ nguyên.
"""

from __future__ import annotations

from tests.world import run, seed_basic


def _create(w, **fields):
    base = {
        "lesson_id": w.lesson_a1_l1.id,
        "title": "điểm chính",
        "pattern": "〜です",
        "usage": "dùng",
        "examples": [],
    }
    base.update(fields)
    return run(w.catalog.create_grammar_point(**base))


def _saved(w, point_id):
    return run(
        w.grammar_points.get_by_id(
            point_id, include_deleted=True, include_inactive=True
        )
    )


def test_create_example_reading_meaning_whitespace_normalized():
    w = seed_basic()
    point = _create(
        w,
        examples_list=[
            {
                "sentence_jp": "  学生です。  ",
                "reading": "   ",
                "meaning_vi": "  là học sinh  ",
            },
            {
                "sentence_jp": "先生です。",
                "reading": " せんせい です ",
                "meaning_vi": "\t\n",
            },
        ],
    )

    rows = _saved(w, point.id).examples_list
    assert rows[0]["sentence_jp"] == "学生です。"
    assert rows[0]["reading"] is None
    assert rows[0]["meaning_vi"] == "là học sinh"
    assert rows[1]["reading"] == "せんせい です"
    assert rows[1]["meaning_vi"] is None


def test_create_url_source_url_whitespace_normalized():
    w = seed_basic()
    point = _create(
        w, url="   ", source_title="Nguồn", source_url="  "
    )
    assert _saved(w, point.id).url is None

    point2 = _create(
        w,
        title="điểm hai",
        url="  https://example.com/a  ",
        source_title="Nguồn",
        source_url=" https://example.com/b ",
    )
    saved = _saved(w, point2.id)
    assert saved.url == "https://example.com/a"


def test_update_example_whitespace_and_partial_keeps_rest():
    w = seed_basic()
    point = _create(
        w,
        examples_list=[
            {
                "sentence_jp": "学生です。",
                "reading": "がくせいです",
                "meaning_vi": "là học sinh",
            }
        ],
    )

    run(
        w.catalog.update_grammar_point(
            point.id,
            examples_list=[
                {
                    "sentence_jp": " 先生です。 ",
                    "reading": "  ",
                    "meaning_vi": " là giáo viên ",
                }
            ],
            url="  ",
        )
    )
    saved = _saved(w, point.id)
    assert saved.title == "điểm chính"
    assert saved.url is None
    rows = saved.examples_list
    assert rows[0]["sentence_jp"] == "先生です。"
    assert rows[0]["reading"] is None
    assert rows[0]["meaning_vi"] == "là giáo viên"
