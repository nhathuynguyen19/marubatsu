"""Regression Admin 768px: trang không tràn ngang vì bảng min-w-[640px].

QA release gộp #409 (13/12/2026) đo Admin 768x1024 sáng/tối
``documentElement.scrollWidth == 879``. Bảng Từ vựng/Tài khoản đã nằm
trong ``overflow-x-auto`` nên tự cuộn trong khung; phần đẩy trang rộng
ra là hàng điều khiển Từ vựng (2 dropdown + tìm kiếm + lọc + nút Thêm
từ = 627px) nằm trong cột nội dung chỉ 496px sau sidebar 232px, nút
Thêm từ bị đẩy tới x=879.

Sửa: hàng điều khiển của Từ vựng/Tài khoản/Ngữ pháp được ``flex-wrap``
để xuống hàng ở tablet, ô tìm kiếm giữ tối thiểu 220px để không bị bóp mất chữ,
các cột chứa bảng có ``min-w-0`` để co theo khung thật. Bảng giữ ``min-w-[640px]`` và cuộn ngang trong
wrapper, không làm trang tràn.
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/src/content/admin/index.html").read_text(
    encoding="utf-8"
)
GENERATED = [
    (ROOT / "frontend/quan-tri.html").read_text(encoding="utf-8"),
    (ROOT / "frontend/content-only/admin.html").read_text(encoding="utf-8"),
]


def test_admin_content_column_can_shrink_beside_sidebar():
    assert '<main class="flex-1 min-w-0 ' in SRC
    assert '<div id="adminBox" class="hidden min-w-0 space-y-4">' in SRC
    for tab in ("vocab", "accounts", "grammar"):
        assert f'id="tab-{tab}"' in SRC
        section = SRC.split(f'id="tab-{tab}"', 1)[1].split(">", 1)[0]
        assert "min-w-0" in section, tab


def test_admin_toolbars_wrap_instead_of_pushing_page_wide():
    # Ba hàng điều khiển có ô tìm kiếm: Từ vựng, Tài khoản, Ngữ pháp.
    assert SRC.count(
        'class="flex flex-col sm:flex-row flex-wrap gap-3"'
    ) == 3
    assert 'class="flex flex-col sm:flex-row gap-3"' not in SRC
    # Ô tìm kiếm co được thay vì giữ bề rộng nội dung tối thiểu.
    assert SRC.count('class="relative flex-1 min-w-[220px]"') == 3


def test_admin_tables_scroll_inside_wrapper_not_page():
    assert SRC.count('class="w-full text-sm min-w-[640px]"') == 2
    assert SRC.count('<div class="overflow-x-auto min-w-0">') == 2
    assert SRC.count(
        '<section class="min-w-0 rounded-2xl bg-white '
    ) == 2


def test_generated_admin_pages_carry_overflow_fix():
    for html in GENERATED:
        assert 'class="flex flex-col sm:flex-row flex-wrap gap-3"' in html
        assert '<div class="overflow-x-auto min-w-0">' in html
        assert 'class="flex flex-col sm:flex-row gap-3"' not in html
