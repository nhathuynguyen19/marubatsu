"""Regression: reflow 320px (WCAG 1.4.10) — ra 16/12/2026.

O 320 CSS px (zoom 400% tren 1280 / may hep):
- header landing /gioi-thieu tran 19px, CTA "Hoc thu" bi cat mep phai;
- topbar chatbot nut cai dat vuot mep phai 19px (right=339/320).
Khoa media <=359px thu gap/padding/brand-txt, giu chieu cao cham 44/40.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_landing_header_reflow_320():
    for rel in ("frontend/src/partials/header-landing.html",
                "frontend/gioi-thieu.html"):
        src = _read(rel)
        assert "@media(max-width:359px)" in src, rel
        block = src.split("@media(max-width:359px)")[1].split("</style>")[0]
        assert ".landing-header-inner{padding-left:8px;padding-right:8px;gap:4px}" in block, rel
        assert ".landing-header-actions{gap:4px}" in block, rel
        assert "header #authArea a{padding:0 6px !important}" in block, rel
        assert ".landing-cta{padding-left:8px;padding-right:8px}" in block, rel


def test_chatbot_topbar_reflow_320():
    src = _read("frontend/assets/chatbot.js")
    assert "@media(max-width:359px)" in src
    block = src.split("@media(max-width:359px)")[1].split("\n}\n")[0]
    assert ".mb-topbar{padding:8px 6px;gap:4px}" in block
    assert ".mb-brand-txt{max-width:32px}" in block
    assert ".mb-btn-new{padding:6px 8px}" in block
