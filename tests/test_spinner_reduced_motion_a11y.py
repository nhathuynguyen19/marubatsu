"""Regression: spinner ton trong prefers-reduced-motion + thong bao trang thai.

Ra a11y 15/12/2026: animation home/gioi-thieu/ranking/study/chatbot/
logout da tat khi nguoi dung giam chuyen dong, nhung 3 spinner con quay
vo han bat chap cai dat do: row-spinner o Ghi chep (add-words), icon
Dong bo (auth.js) va tab-loading (tab-shell.js). Spinner Ghi chep con
co aria-label tren div khong role nen trinh doc man hinh co the bo qua
trang thai dang luu. Khoa: reduced-motion tat quay (giu vong tinh de
van thay dang cho), spinner Ghi chep role=status.
"""

from __future__ import annotations

import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_addwords_row_spinner_reduced_motion_and_status_role():
    src = _read("frontend/src/content/add-words/index.html")
    assert "animation: row-spin .7s linear infinite" in src
    assert re.search(
        r"@media \(prefers-reduced-motion: reduce\)\s*\{[^}]*"
        r"\.row-spinner::before\s*\{\s*animation: none",
        src,
    ), "row-spinner phai tat quay khi reduced-motion"
    assert "spin.setAttribute('role', 'status')" in src
    assert "spin.setAttribute('aria-label', 'Đang lưu từ này')" in src
    # Ban generated phai mang cung rule (khong chi source).
    gen = _read("frontend/content-only/add-words.html")
    assert "prefers-reduced-motion" in gen and ".row-spinner::before" in gen
    assert "setAttribute('role', 'status')" in gen


def test_sync_icon_spinner_reduced_motion():
    src = _read("frontend/assets/auth.js")
    assert "marubatsu-sync-spin" in src
    assert re.search(
        r"prefers-reduced-motion: reduce\)\{#syncIcon\{animation:none",
        src,
    ), "icon Dong bo phai tat quay khi reduced-motion"


def test_tab_loading_spinner_reduced_motion():
    src = _read("frontend/assets/tab-shell.js")
    assert "tab-spin" in src
    assert "prefers-reduced-motion: reduce" in src
    assert re.search(
        r"#tab-loading span\{animation:none",
        src,
    ), "tab-loading phai tat quay khi reduced-motion"
    # Trang thai dang tai van thong bao qua role=status san co.
    assert "loadingEl.setAttribute('role', 'status')" in src
