"""Admin ngữ pháp trường văn bản chưa chuẩn hóa NFC.

Exact-sequence: tạo điểm ngữ pháp với title/pattern/usage/
meaning_vi/formula/notes/search_keywords và ví dụ dạng NFD
(tiếng Việt xếp dấu, dakuten kết hợp), sửa điểm đang tốt.
Tag/nguồn đã NFC (#814) và nghĩa từ đã NFC (#844) nhưng
trường văn bản lõi mới strip nên cùng một nội dung lưu hai
dạng tùy client. Sau sửa phải lưu NFC, khoảng trắng bên
trong giữ nguyên, fullwidth/zero-width không gộp (không
NFKC), trống/chặn trống giữ nguyên.
"""

from __future__ import annotations

import unicodedata

from tests.world import run, seed_basic


def nfd(s: str) -> str:
    return unicodedata.normalize("NFD", s)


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


def test_create_grammar_core_text_nfd_saved_nfc():
    w = seed_basic()
    point = _create(
        w,
        title="  " + nfd("thể bị động") + "  ",
        pattern=nfd("〜ができます"),
        usage=nfd("dùng khi nói khả năng"),
        meaning_vi=nfd("có thể làm được"),
        formula=nfd("động từ thể từ điển + ことができる"),
        notes=nfd("chú ý trợ từ が"),
        search_keywords=nfd("khả năng bị động"),
    )
    saved = _saved(w, point.id)
    assert saved.title == "thể bị động"
    assert saved.pattern == "〜ができます"
    assert saved.usage == "dùng khi nói khả năng"
    assert saved.meaning_vi == "có thể làm được"
    assert saved.formula == "động từ thể từ điển + ことができる"
    assert saved.notes == "chú ý trợ từ が"
    assert saved.search_keywords == "khả năng bị động"


def test_create_grammar_examples_nfd_saved_nfc():
    w = seed_basic()
    point = _create(
        w,
        examples_list=[
            {
                "sentence_jp": nfd("日本語が話せます。"),
                "reading": nfd("にほんごがはなせます"),
                "meaning_vi": nfd("tôi nói được tiếng Nhật"),
            }
        ],
    )
    rows = _saved(w, point.id).examples_list
    assert rows[0]["sentence_jp"] == "日本語が話せます。"
    assert rows[0]["reading"] == "にほんごがはなせます"
    assert rows[0]["meaning_vi"] == "tôi nói được tiếng Nhật"


def test_update_grammar_text_nfd_saved_nfc_partial_keeps_rest():
    w = seed_basic()
    point = _create(w)
    run(
        w.catalog.update_grammar_point(
            point.id,
            title=nfd("thể sai khiến"),
            meaning_vi=nfd("bắt ai làm gì"),
            examples_list=[
                {
                    "sentence_jp": nfd("先生が学生に本を読ませます。"),
                    "reading": nfd("せんせいががくせいにほんをよませます"),
                    "meaning_vi": nfd("giáo viên bắt học sinh đọc sách"),
                }
            ],
        )
    )
    saved = _saved(w, point.id)
    assert saved.title == "thể sai khiến"
    assert saved.pattern == "〜です"
    assert saved.meaning_vi == "bắt ai làm gì"
    rows = saved.examples_list
    assert rows[0]["sentence_jp"] == "先生が学生に本を読ませます。"
    assert rows[0]["reading"] == "せんせいががくせいにほんをよませます"
    assert rows[0]["meaning_vi"] == "giáo viên bắt học sinh đọc sách"


def test_grammar_text_inner_space_fullwidth_zerowidth_kept():
    w = seed_basic()
    point = _create(
        w,
        title="ＡＢ  CD",
        usage="dòng một\n\ndòng hai",
        notes="a\u200bb",
        meaning_vi="   ",
    )
    saved = _saved(w, point.id)
    assert saved.title == "ＡＢ  CD"
    assert saved.usage == "dòng một\n\ndòng hai"
    assert saved.notes == "a\u200bb"
    assert saved.meaning_vi is None
