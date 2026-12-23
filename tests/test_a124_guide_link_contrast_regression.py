"""A124: beginner guide link on guest hero was near-invisible in light mode.

`.bg-open-link` had no CSS rule, so #beginnerHomeOpen rendered with
default button colours on the navy guest-stage hero (~1.04:1).
Fix: brand colour on the light card, white text + amber underline on
the navy guest hero, 44px target, visible focus ring.
"""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/src/content/home/index.html").read_text(encoding="utf-8")
GEN = (ROOT / "frontend/home.html").read_text(encoding="utf-8")


def _lum(hex_color):
    rgb = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    rgb = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
           for c in rgb]
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def _contrast(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def test_guide_link_rule_exists_src_and_generated():
    for text in (SRC, GEN):
        assert ".hm .bg-open-link{" in text
        assert ".hm .guest-stage .bg-open-link{color:#fff" in text
        assert "text-decoration-color:#FBBF24" in text
        assert 'id="beginnerHomeOpen"' in text


def test_white_on_every_guest_hero_gradient_stop_aa():
    for stop in ("#243A61", "#2F4B7C", "#3E5C94"):
        assert _contrast("#FFFFFF", stop) >= 4.5, stop


def test_brand_on_light_card_aa():
    assert _contrast("#2F4B7C", "#FFFFFF") >= 4.5
    assert _contrast("#2F4B7C", "#E8EDF5") >= 4.5
