"""Regression nét kana: toàn bộ 92 chữ khớp KanjiVG ghim r20260714.

Rà 14/12/2026: 80/92 path trùng hệt KanjiVG; 12 chữ
ねひむゆソヒヤユワぬヌヲ là path tự vẽ lệch nguồn (ね/ゆ/ヒ sai cả
thứ tự/hình nét) đã thay bằng path KanjiVG (CC BY-SA 3.0).
Dựng lại/đối chiếu: scripts/build_kana_strokes_kanjivg.py [--check]
"""

import hashlib
import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DATA = REPO / "frontend" / "assets" / "data" / "kana-strokes.json"

STROKE_COUNTS = {
    "あ": 3, "い": 2, "う": 2, "え": 2, "お": 3, "か": 3, "き": 4,
    "く": 1, "け": 3, "こ": 2, "さ": 3, "し": 1, "す": 2, "せ": 3,
    "そ": 1, "た": 4, "ち": 2, "つ": 1, "て": 1, "と": 2, "な": 4,
    "に": 3, "ね": 2, "の": 1, "は": 3, "ひ": 1, "ふ": 4, "へ": 1,
    "ほ": 4, "ま": 3, "み": 2, "む": 3, "め": 2, "も": 3, "や": 3,
    "ゆ": 2, "よ": 2, "ら": 2, "り": 2, "る": 1, "れ": 2, "ろ": 1,
    "わ": 2, "を": 3, "ん": 1, "ア": 2, "イ": 2, "ウ": 3, "エ": 3,
    "オ": 3, "カ": 2, "キ": 3, "ク": 2, "ケ": 3, "コ": 2, "サ": 3,
    "シ": 3, "ス": 2, "セ": 2, "ソ": 2, "タ": 3, "チ": 3, "ツ": 3,
    "テ": 3, "ト": 2, "ナ": 2, "ニ": 2, "ネ": 4, "ノ": 1, "ハ": 2,
    "ヒ": 2, "フ": 1, "ヘ": 1, "ホ": 4, "マ": 2, "ミ": 3, "ム": 2,
    "メ": 2, "モ": 3, "ヤ": 2, "ユ": 2, "ヨ": 3, "ラ": 2, "リ": 2,
    "ル": 2, "レ": 1, "ロ": 3, "ワ": 2, "ン": 2, "ぬ": 2, "ヌ": 2,
    "ヲ": 3,
}

# Điểm bắt đầu từng nét của 12 chữ đã thay: khóa thứ tự nét chuẩn,
# vd ヒ nét 1 là gạch ngang giữa (35.38,44.5) không phải gạch trên,
# ゆ nét 1 là vòng trái trước nét dọc, ね nét 2 bắt đầu trái-giữa.
FIXED_STARTS = {
    "ね": ["M33.29,14.5", "M17.16,37.88"],
    "ひ": ["M20,25.12"],
    "む": ["M19.59,31.65", "M37.02,15.5", "M78.52,36.25"],
    "ゆ": ["M21.05,25.38", "M58.42,16.75"],
    "ソ": ["M23.5,25.5", "M83.5,21"],
    "ヒ": ["M35.38,44.5", "M31,17.62"],
    "ヤ": ["M18,45.75", "M38.47,19.38"],
    "ユ": ["M29.5,35.38", "M17,76.88"],
    "ワ": ["M25,23.62", "M27.75,26.38"],
    "ぬ": ["M25.38,28.5", "M57.12,19.25"],
    "ヌ": ["M33.38,27.62", "M44.88,46.38"],
    "ヲ": ["M30.24,25.14", "M29,46.69", "M78,22.88"],
}


def load():
    return json.loads(DATA.read_text(encoding="utf-8"))


def test_all_92_kana_stroke_counts():
    data = load()
    assert {ch: len(entry["p"]) for ch, entry in data.items()} == STROKE_COUNTS


def test_fixed_12_stroke_order_starts():
    data = load()
    for ch, starts in FIXED_STARTS.items():
        assert [p.split("c")[0] for p in data[ch]["p"]] == starts, ch


def test_dataset_matches_pinned_kanjivg_snapshot():
    canonical = json.dumps(load(), ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    assert digest == "259d8f6a41ebc217c3f6d40d972a78d3890de71d11e375c4cc4efe6aba9b69c5"


def test_attribution_kana_kanji_kanjivg_cc_by_sa():
    footer = (REPO / "frontend/src/partials/footer.html").read_text(encoding="utf-8")
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    script = (REPO / "scripts/build_kana_strokes_kanjivg.py").read_text(encoding="utf-8")
    assert "Dữ liệu nét kana/kanji:" in footer
    assert "CC BY-SA 3.0" in footer
    assert "Dữ liệu kana: © Marubatsu" not in footer
    assert "Dữ liệu nét kana/kanji" in readme
    assert "r20260714" in readme and "r20260714" in script
