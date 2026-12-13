"""Bài gốc theo occurrence sớm nhất (Chủ tịch duyệt 13/12/2026).

Thuần hàm, không DB — service, seed và script import đợt dùng chung
một luật thứ tự: khóa (A1-1 → A1-2 → A2-1…, so số) → số bài →
Katsudoo trước Rikai. `words.lesson_id` luôn là bài của occurrence
sớm nhất của chính từ đó; đa reading mỗi bản tính riêng theo
occurrence của bản đó.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from uuid import UUID


def course_order_key(code: str) -> tuple[int, int, str]:
    """Thứ tự khóa theo L2: A1-1 → A1-2 → A2-1 → ... (so số, không
    so chuỗi — "A2-10" phải sau "A2-9"). Mã lạ thì xếp cuối."""
    m = re.fullmatch(r"A(\d+)-(\d+)", code.strip())
    if m:
        return (int(m.group(1)), int(m.group(2)), "")
    return (999, 0, code)


def lesson_order_key(
    course_code: str,
    lesson_number: int,
    book_type: str | None,
    lesson_id: UUID,
) -> tuple[tuple[int, int, str], int, int, UUID]:
    """Khóa so bài: khóa → số bài → Katsudoo (0) trước Rikai (1)."""
    return (
        course_order_key(course_code),
        lesson_number,
        0 if book_type == "Katsudoo" else 1,
        lesson_id,
    )


def earliest_lesson_id(
    rows: Iterable[tuple[str, int, str | None, UUID]],
) -> UUID | None:
    """Bài sớm nhất từ các dòng (course_code, lesson_number,
    book_type, lesson_id) của occurrence một từ. Rỗng → None
    (từ không occurrence giữ nguyên bài gốc hiện tại)."""
    best_key = None
    best_id: UUID | None = None
    for course_code, lesson_number, book_type, lesson_id in rows:
        key = lesson_order_key(
            course_code, lesson_number, book_type, lesson_id
        )
        if best_key is None or key < best_key:
            best_key = key
            best_id = lesson_id
    return best_id
