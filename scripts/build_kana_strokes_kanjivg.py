"""Dựng frontend/assets/data/kana-strokes.json từ KanjiVG.

Nguồn duy nhất: KanjiVG (https://kanjivg.tagaini.net) © Ulrich Apel
và cộng tác viên, giấy phép Creative Commons Attribution-Share
Alike 3.0 (https://creativecommons.org/licenses/by-sa/3.0/).
Ghi công ở footer trang web + README. KHÔNG chép dữ liệu nét từ
nguồn không rõ giấy phép, không tự vẽ path thay thế.

Danh sách 92 kana lấy từ file hiện có (thứ tự giữ nguyên); path
của từng chữ tải từ SVG KanjiVG ghim phiên bản r20260714 (cùng
phiên bản scripts/seed_kanji_strokes_kanjivg.py), lấy theo đúng
thứ tự vẽ. Chữ nào nguồn không có thì dừng, không ghi file dở.

Chạy: python3 scripts/build_kana_strokes_kanjivg.py [--check]
--check: chỉ đối chiếu file hiện có với nguồn, không ghi.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "frontend" / "assets" / "data" / "kana-strokes.json"
KANJIVG_VERSION = "r20260714"
KANJIVG_URL = (
    "https://raw.githubusercontent.com/KanjiVG/kanjivg/"
    + KANJIVG_VERSION
    + "/kanji/{codepoint:05x}.svg"
)


def paths_from_svg(svg_text: str) -> list[str]:
    root = ET.fromstring(svg_text)
    return [
        el.get("d")
        for el in root.iter()
        if el.tag.endswith("path") and el.get("d")
    ]


def fetch_paths(character: str) -> list[str]:
    url = KANJIVG_URL.format(codepoint=ord(character))
    with urllib.request.urlopen(url, timeout=30) as resp:
        paths = paths_from_svg(resp.read().decode("utf-8"))
    if not paths:
        raise SystemExit(f"KanjiVG không có nét cho {character!r}: {url}")
    return paths


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    current = json.loads(OUT.read_text(encoding="utf-8"))
    built = {ch: {"p": fetch_paths(ch)} for ch in current}
    diff = [ch for ch in current if current[ch] != built[ch]]
    if args.check:
        print(f"lệch nguồn KanjiVG {KANJIVG_VERSION}: {len(diff)} {''.join(diff)}")
        return 1 if diff else 0
    OUT.write_text(
        json.dumps(built, ensure_ascii=False, separators=(", ", ": ")) + "\n",
        encoding="utf-8",
    )
    print(f"đã ghi {len(built)} kana từ KanjiVG {KANJIVG_VERSION}; đổi {len(diff)}: {''.join(diff)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
