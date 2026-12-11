"""Test chuyển SVG KanjiVG (CC BY-SA 3.0) sang stroke_data."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "seed_kanjivg",
    Path(__file__).parent.parent
    / "scripts"
    / "seed_kanji_strokes_kanjivg.py",
)
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)

SVG = """<svg xmlns="http://www.w3.org/2000/svg">
<g id="kvg:StrokePaths_0652f">
<path id="kvg:0652f-s1" d="M18.6,34.03c2.9,0.6,5.56,0.36,8.27-0.03"/>
<path id="kvg:0652f-s2" d="M51.97,11.88c1,2,2,4,3,6"/>
</g>
<g id="kvg:StrokeNumbers_0652f"><text>1</text></g>
</svg>"""


def test_stroke_data_from_svg_order_and_median():
    data = mod.stroke_data_from_svg(SVG)
    assert len(data["p"]) == 2
    assert data["p"][0].startswith("M18.6,34.03")
    assert len(data["m"]) == 2
    assert len(data["m"][0]) == mod.SAMPLES_PER_STROKE * 2
    # Điểm đầu median xấp xỉ điểm đầu path nhân tỉ lệ 1000/109.
    assert abs(data["m"][0][0] - round(18.6 * 1000 / 109)) <= 2


def test_sample_path_line():
    median = mod.sample_path("M10,10L90,10")
    assert median[0] == round(10 * 1000 / 109)
    assert median[-2] == round(90 * 1000 / 109)
