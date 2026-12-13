"""Regression chuẩn hóa Unicode/dấu cho mọi truy vấn dữ liệu.

Lỗi live 14/12: Tra cứu tìm "chao" ra nghĩa "chào" nhưng tìm
"chào" (dạng tách dấu kết hợp NFD) không ra. Chuẩn hóa phải tổng
quát theo Unicode, không bảng vá từng chữ: query/data ở NFC, NFD,
hoa, thường, có dấu hay không dấu đều khớp nhau ở module search
chung frontend và truy vấn backend Ngữ pháp/Kiến thức nền.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unicodedata
from pathlib import Path

import pytest

from app.search_text import normalize_search_text, search_text_matches
from tests.world import run, seed_basic

ROOT = Path(__file__).resolve().parents[1]

# Mỗi nhóm nguyên âm tiếng Việt + đ: (có dấu, không dấu).
GROUPS = [
    ("chào", "chao"),
    ("cắt", "cat"),
    ("cân", "can"),
    ("kẻ", "ke"),
    ("kế", "ke"),
    ("kỉ", "ki"),
    ("cọ", "co"),
    ("cổ", "co"),
    ("cờ", "co"),
    ("cụ", "cu"),
    ("cứ", "cu"),
    ("kỷ", "ky"),
    ("đường", "duong"),
    ("ướt", "uot"),
    ("tiếng Việt", "tieng viet"),
    ("ĐƯỜNG ƯỚT", "duong uot"),
]


def variants(text: str) -> list[str]:
    return [
        text,
        unicodedata.normalize("NFC", text),
        unicodedata.normalize("NFD", text),
        text.upper(),
        unicodedata.normalize("NFD", text.upper()),
    ]


def test_python_normalize_all_vietnamese_groups_nfc_nfd():
    for accented, plain in GROUPS:
        for form in variants(accented) + variants(plain):
            assert normalize_search_text(form) == plain, form
        # Dữ liệu có dấu khớp query mọi dạng và ngược lại.
        for data in variants(accented):
            for query in variants(accented) + variants(plain):
                assert search_text_matches(query, f"nghĩa {data} hay")


def test_python_normalize_keeps_japanese_dakuten():
    assert normalize_search_text("ガ") == "が"
    assert normalize_search_text("カ\u3099") == "が"
    assert normalize_search_text("か\u3099") == "が"
    assert normalize_search_text("が") != normalize_search_text("か")
    assert normalize_search_text("モン") == "もん"


HARNESS = r"""
global.window = {};
require(process.argv[1]);
const S = window.MarubatsuSearch;
const groups = JSON.parse(process.argv[2]);
const out = { normalized: [], matches: [], highlights: [] };
for (const [accented, plain] of groups) {
  const forms = [
    accented, accented.normalize('NFC'), accented.normalize('NFD'),
    accented.toUpperCase(), accented.toUpperCase().normalize('NFD'),
    plain, plain.toUpperCase()
  ];
  out.normalized.push(forms.map((f) => S.normalize(f)));
  out.matches.push(forms.every((q) => S.matches(
    { written_form: '挨拶', reading: 'あいさつ',
      meaning: 'nghĩa ' + accented.normalize('NFD') + ' hay' }, q)));
  out.highlights.push(S.highlight(
    'Xin ' + accented.normalize('NFD') + ' bạn', plain.toUpperCase()));
}
out.kana = ['ガ', 'カ\u3099', 'か\u3099', 'が', 'か', 'モン']
  .map((s) => S.normalize(s));
out.fields = S.matchesFields('cha\u0300o', ['Xin chào']);
console.log(JSON.stringify(out));
"""


def test_js_search_module_all_vietnamese_groups_nfc_nfd():
    node = shutil.which("node")
    if not node:
        pytest.skip("không có node")
    proc = subprocess.run(
        [
            node,
            "-e",
            HARNESS,
            str(ROOT / "frontend/assets/search.js"),
            json.dumps(GROUPS, ensure_ascii=False),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    out = json.loads(proc.stdout)
    for (accented, plain), normalized, matched, highlighted in zip(
        GROUPS, out["normalized"], out["matches"], out["highlights"]
    ):
        assert normalized == [plain] * len(normalized), accented
        assert matched is True, accented
        nfd = unicodedata.normalize("NFD", accented)
        assert highlighted == f"Xin <mark>{nfd}</mark> bạn"
    assert out["kana"] == ["が", "が", "が", "が", "か", "もん"]
    assert out["fields"] is True


def test_backend_grammar_and_foundations_query_unicode():
    w = seed_basic()
    point = run(
        w.catalog.create_grammar_point(
            lesson_id=w.lesson_a1_l1.id,
            title="Chào hỏi",
            pattern="おはようございます",
            usage="dùng buổi sáng",
            examples=[],
            meaning_vi=unicodedata.normalize("NFD", "chào buổi sáng"),
            tags=["Đường ướt"],
            examples_list=[{
                "sentence_jp": "おはようございます。",
                "meaning_vi": "Chào buổi sáng.",
            }],
        )
    )
    for q in ("chao", "chào", "CHÀO", "cha\u0300o", "buoi sang"):
        found = run(w.catalog.list_grammar_by_course(query=q))
        assert point.id in [p.id for p in found], q
    for tag in ("duong uot", "ĐƯỜNG ƯỚT", "đu\u031bo\u031b\u0300ng u\u031bo\u031b\u0301t"):
        found = run(w.catalog.list_grammar_by_course(tag=tag))
        assert [p.id for p in found] == [point.id], tag

    foundation = run(
        w.catalog.create_foundation(
            is_admin=True,
            topic=unicodedata.normalize("NFD", "Đường ướt"),
            content="nội dung",
            group_name="Chào hỏi",
            slug="duong-uot",
            summary="tiếng Việt",
            tags=["Ướt"],
            level="A1",
            search_keywords="",
        )
    )
    for q in ("duong", "đường", "ĐƯỜNG", "đu\u031bo\u031b\u0300ng"):
        items, total = run(w.catalog.list_foundations(q=q))
        assert foundation.id in [x.id for x in items], q
        assert total >= 1
    for tag in ("uot", "ƯỚT", "u\u031bo\u031b\u0301t"):
        items, _ = run(w.catalog.list_foundations(tag=tag))
        assert foundation.id in [x.id for x in items], tag
    items, _ = run(w.catalog.list_foundations(group_name="chao hoi"))
    assert foundation.id in [x.id for x in items]


def test_all_frontend_data_queries_use_shared_normalize():
    """Khóa các đường lọc dữ liệu không quay lại toLowerCase riêng."""
    checks = {
        "frontend/src/content/lookup/index.html": [
            "window.MarubatsuSearch.normalize(pageSearch.value",
            "search: window.MarubatsuSearch.searchText(",
        ],
        "frontend/src/content/grammar/index.html": [
            "window.MarubatsuSearch.matchesFields(currentQuery",
        ],
        "frontend/src/content/foundations/index.html": [
            "MarubatsuSearch.normalize(q)",
        ],
        "frontend/src/content/kanji/index.html": [
            "return S.matches(",
        ],
        "frontend/src/content/add-words/index.html": [
            "window.MarubatsuSearch.matches(w, q)",
        ],
        "frontend/src/content/admin/index.html": [
            "window.MarubatsuSearch.matches(w, q)",
            "window.MarubatsuSearch.matchesFields(q, [u.email",
            "window.MarubatsuSearch.matchesFields(q, [",
        ],
    }
    for rel, needles in checks.items():
        text = (ROOT / rel).read_text(encoding="utf-8")
        for needle in needles:
            assert needle in text, (rel, needle)
    search_js = (ROOT / "frontend/assets/search.js").read_text(
        encoding="utf-8"
    )
    assert "normalize('NFD')" in search_js
    assert "VI_DIACRITICS" not in search_js
