"""Regression Admin 768px: trang không tràn ngang vì toolbar/bảng.

QA release gộp #409 (13/12/2026) đo Admin 768x1024 sáng/tối
``documentElement.scrollWidth == 879``. Bản sửa đã có trên main nhưng
dev/Manager/Admin/Jinja làm mất một phần: toolbar Tài khoản/Ngữ pháp
không ``flex-wrap``, cột nội dung và wrapper bảng thiếu ``min-w-0``.
Nếu deploy dev nguyên trạng, lỗi tràn ngang tablet quay lại.

Khóa đúng hình học an toàn trên dev hiện hành: cột nội dung co được
cạnh sidebar, mọi tabpanel co được, ba toolbar tìm kiếm xuống hàng,
ô tìm kiếm giữ tối thiểu 220px, bảng ``min-w-[640px]`` chỉ cuộn trong
wrapper. Không đổi hành vi/API/dữ liệu Admin/Manager.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "frontend/src/content/admin/index.html").read_text(
    encoding="utf-8"
)
GENERATED = [
    (ROOT / "frontend/quan-tri.html").read_text(encoding="utf-8"),
    (ROOT / "frontend/content-only/admin.html").read_text(encoding="utf-8"),
]


def _opening_tag(html: str, element_id: str) -> str:
    match = re.search(
        rf'<[^>]+\bid="{re.escape(element_id)}"[^>]*>', html
    )
    assert match, element_id
    return match.group(0)


def test_admin_content_column_and_tabpanels_can_shrink_beside_sidebar():
    assert '<main id="mainContent" tabindex="-1" class="flex-1 min-w-0 ' in SRC
    assert '<div id="adminBox" class="hidden min-w-0 space-y-4">' in SRC
    for tab in (
        "vocab",
        "accounts",
        "grammar",
        "foundations",
        "chatbot-prompt",
        "feedback",
        "audit",
    ):
        assert "min-w-0" in _opening_tag(SRC, f"tab-{tab}"), tab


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
        assert '<main id="mainContent" tabindex="-1" class="flex-1 min-w-0 ' in html
        assert 'class="flex flex-col sm:flex-row flex-wrap gap-3"' in html
        assert '<div class="overflow-x-auto min-w-0">' in html
        assert 'class="flex flex-col sm:flex-row gap-3"' not in html
