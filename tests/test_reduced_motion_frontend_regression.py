"""Regression: reduced-motion toan frontend (ra 16/12/2026).

Truoc sua, khi prefers-reduced-motion: reduce van con:
- pull-refresh spin quay vo han (chi cham lai 2.4s) + snap-back .28s;
- study tour glide .3s top/left/width/height, copyToast, chevron,
  transition-colors Tailwind, net kana ve .55s/net cach nhau .6s;
- 6 cho scrollIntoView behavior smooth vo dieu kien
  (study x2, lookup, add-words x2, kanji) — CSS scroll-behavior
  khong thang duoc behavior smooth ghi ro trong JS;
- ALTCHA --altcha-*-transition-duration .6s (shadow DOM vendor,
  chi ke thua bien CSS tu ngoai).
GIF linh vat da dung PNG tinh qua <picture media> (home + chatbot).
Khoa: lop toan cuc trong tools/input.css -> app.css ep moi
animation/transition ve ~0, iteration 1, delay 0, scroll auto;
pull-refresh + kana tu tat tai cho; smooth-scroll JS phai hoi
matchMedia truoc.
"""

from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_global_reduced_motion_layer_in_input_and_app_css():
    for rel in ("tools/input.css", "frontend/assets/app.css"):
        src = _read(rel)
        assert "REDUCED-MOTION-BEGIN" in src, rel
        block = src.split("REDUCED-MOTION-BEGIN")[1].split(
            "REDUCED-MOTION-END")[0]
        assert "@media (prefers-reduced-motion: reduce)" in block, rel
        for decl in ("animation-duration: 0.01ms !important",
                     "animation-iteration-count: 1 !important",
                     "animation-delay: 0s !important",
                     "transition-duration: 0.01ms !important",
                     "transition-delay: 0s !important",
                     "scroll-behavior: auto !important",
                     "--altcha-transition-duration: 0.01ms",
                     "--altcha-checkbox-transition-duration: 0.01ms"):
            assert decl in block, (rel, decl)


def test_pull_refresh_spin_stops_not_slows():
    src = _read("frontend/assets/pull-refresh.js")
    assert "animation-duration: 2.4s" not in src
    assert re.search(
        r"@media \(prefers-reduced-motion: reduce\) \{[^}]*"
        r"\.pull-refresh-spin \{ animation: none",
        src,
    ), "pull-refresh spin phai dung han khi reduced-motion"
    # Snap-back inline transition cung phai tat.
    assert "prefers-reduced-motion: reduce" in src.split(
        "function setTransition")[1].split("function resetPull")[0]


def test_no_unconditional_smooth_scrollinto_view():
    offenders = []
    roots = [ROOT / "frontend/src", ROOT / "frontend/assets"]
    for base in roots:
        for path in sorted(base.rglob("*")):
            if path.suffix not in (".html", ".js"):
                continue
            if re.search(r"\.[0-9a-f]{12}\.", path.name):
                continue
            if path.name == "altcha.min.js":
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for m in re.finditer(
                    r"behavior\s*:\s*['\"]smooth['\"]", text):
                line = text.count("\n", 0, m.start()) + 1
                offenders.append(f"{path.relative_to(ROOT)}:{line}")
    assert offenders == [], offenders


def test_kana_stroke_draw_skips_transition_when_reduced():
    src = _read("frontend/src/content/kana/index.html")
    fn = src.split("function playStrokeAnimation")[1].split(
        "function openKanaModal")[0]
    assert "prefers-reduced-motion: reduce" in fn
    # Ban generated phai mang cung guard.
    gen = _read("frontend/bang-chu-cai.html")
    assert "prefers-reduced-motion: reduce" in gen


def test_mascot_gif_has_static_png_for_reduced_motion():
    home = _read("frontend/src/content/home/index.html")
    assert ('<source media="(prefers-reduced-motion: reduce)" '
            'srcset="assets/img/chatbot-mascot-idle-front.png">') in home
    chat = _read("frontend/assets/chatbot.js")
    assert "src.setAttribute('media', '(prefers-reduced-motion: reduce)')" in chat
