"""Ví dụ seed cho 13 điểm Ngữ pháp examples rỗng (Giáo dục rà 12/12)."""

from scripts.grammar_examples_seed_data import (
    GRAMMAR_EXAMPLES_SEED,
    examples_for,
)
from scripts.seed_grammar import _example_rows


def test_13_points_each_2_examples_complete():
    assert len(GRAMMAR_EXAMPLES_SEED) == 13
    for prefix, fragment, examples in GRAMMAR_EXAMPLES_SEED:
        assert len(examples) == 2, prefix
        for ex in examples:
            assert ex["sentence_jp"].endswith("。")
            assert ex["reading"].strip()
            assert ex["meaning_vi"].strip()


def test_examples_match_pattern_keywords():
    checks = {
        "265-1": "と", "267-1": "住んでいます", "270-1": "の",
        "284-1": "好き", "288-1": "を", "290-1": None,
        "307-1": "好きな", "310-1": "で", "312-1": None,
        "328-1": "あります", "330-1": "います",
    }
    for prefix, fragment, examples in GRAMMAR_EXAMPLES_SEED:
        kw = checks.get(prefix)
        if kw:
            assert all(kw in ex["sentence_jp"] for ex in examples), prefix
    by_prefix = {p: e for p, _, e in GRAMMAR_EXAMPLES_SEED}
    assert "よく" in by_prefix["290-1"][0]["sentence_jp"]
    assert "あまり" in by_prefix["290-1"][1]["sentence_jp"]
    assert "くない" in by_prefix["312-1"][1]["sentence_jp"]


def test_production_patterns_with_space_match():
    """Regression 12/12: production ``すんで います`` có dấu cách.

    Seed cũ khóa ``すんでいます`` không dấu cách nên 267-1/334-1
    rỗng ví dụ sau seed Gói D. Cả hai dạng phải khớp.
    """
    p267 = examples_for(
        "267-1 — N1 (Person) は N2 (Place) に すんで います。",
        "N1 (Person) は N2 (Place) に すんで います。",
    )
    assert len(p267) == 2
    assert "住んでいます" in p267[0]["sentence_jp"]
    p334 = examples_for(
        "334-1 — N1 (People) は N2 (People) と すんで います。",
        "N1 (People) は N2 (People) と すんで います。",
    )
    assert len(p334) == 2
    assert "と住んでいます" in p334[0]["sentence_jp"]
    # Dạng cũ không dấu cách vẫn khớp (chuẩn hoá khoảng trắng).
    assert examples_for(
        "267-1 — x", "N1 は N2 に すんでいます。"
    ) == p267


def test_two_334_points_disambiguated():
    live = examples_for(
        "334-1 — N1 (People) は N2 (People) と すんで います。",
        "N1 (People) は N2 (People) と すんで います。",
    )
    adj = examples_for("334-1 — N は イA－い です。", "N は イA－い です。")
    assert "と住んでいます" in live[0]["sentence_jp"]
    assert "大きいです" in adj[0]["sentence_jp"]
    assert examples_for("999-9 — lạ", "lạ") == []


def test_example_rows_from_seed_shape():
    class P:
        examples = examples_for("265-1 — N1 と N2", "N1 と N2")

    rows = _example_rows(P())
    assert len(rows) == 2
    assert rows[0]["sentence_jp"] == "私はパンと卵を食べます。"
    assert rows[0]["meaning_vi"]
