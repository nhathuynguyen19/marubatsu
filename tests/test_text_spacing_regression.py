"""Regression: text-spacing WCAG 1.4.12 — ra 16/12/2026.

Ap override chuan (line-height 1.5, letter-spacing 0.12em,
word-spacing 0.16em, p margin-bottom 2em) tren DOM that 21 trang:
- 390px trang chatbot: nut dong topbar vuot mep phai (right=395/390)
  vi .mb-brand flex:none khong co duoc khi chu nut "Moi" gian ra;
- 1440px sidebar: tagline "Hoc tieng Nhat moi ngay" bi ellipsis mat
  24px vi class truncate (nowrap + overflow hidden).
Khoa: brand co duoc (flex:0 1 auto; min-width:0) o mobile + panel
noi, tagline bo truncate de xuong dong thay vi mat chu.
"""

from __future__ import annotations

import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_chatbot_brand_shrinkable_under_text_spacing():
    src = _read("frontend/assets/chatbot.js")
    # panel noi >=768px
    assert "#mbChatPanel.mb-chat-float .mb-brand{flex:0 1 auto;min-width:0;gap:8px}" in src
    # mobile sheet <768px
    assert ".mb-brand{gap:8px;flex:0 1 auto;min-width:0}" in src
    assert ".mb-brand{gap:8px;flex:none}" not in src


def test_sidebar_tagline_wraps_instead_of_ellipsis():
    for rel in ("frontend/src/partials/sidebar.html", "frontend/home.html"):
        src = _read(rel)
        assert 'class="side-tagline text-[11px] leading-tight ' in src, rel
        tagline = src.split('class="side-tagline')[1].split(">")[0]
        assert "truncate" not in tagline, rel


def test_ranking_sub_name_wraps_instead_of_ellipsis():
    src = _read("frontend/src/content/ranking/index.html")
    assert "dark:text-gray-400 truncate" not in src


def test_ranking_user_cell_wraps_instead_of_ellipsis():
    src = _read("frontend/src/content/ranking/index.html")
    assert "min-w-0 flex-1 truncate" not in src
