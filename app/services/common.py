"""Kiểu dùng chung + lớp nền cho service — Marubatsu.

Quy ước (theo tầng repository):
- Repository KHÔNG commit — service mới commit, sau khi mọi thay đổi
  trong một thao tác đã xong; lỗi giữa chừng thì rollback.
- Service chỉ phụ thuộc Protocol của repository, KHÔNG phụ thuộc bản
  cài đặt Postgres — unit test tiêm fake repository vào.
- Service KHÔNG tính FSRS (§1.1): trình duyệt tính difficulty /
  stability rồi gửi lên; service chỉ áp máy trạng thái (§3.2) +
  kiểm tra luật (§3.4) rồi lưu.
"""

from __future__ import annotations

import functools
import unicodedata
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

# 3 mức chấm của trang → FSRS (§2.4): Again / Hard / Good.
# Easy (G=4) không dùng — trang không có nút "quá dễ".
Grade = Literal["again", "hard", "good"]

# Trạng thái mastery_level (§3.2, Đ2): forgotten là giá trị riêng.
MasteryLevel = Literal["known", "half", "unknown", "forgotten"]

GRADES: tuple[Grade, Grade, Grade] = ("again", "hard", "good")


# Loại phản hồi (bảng feedbacks, V4) + trạng thái xử lý của admin.
FeedbackType = Literal["bug", "suggestion", "question", "other"]
FeedbackStatus = Literal["new", "in_progress", "resolved", "closed"]

FEEDBACK_TYPES: tuple[FeedbackType, ...] = (
    "bug",
    "suggestion",
    "question",
    "other",
)
FEEDBACK_STATUSES: tuple[FeedbackStatus, ...] = (
    "new",
    "in_progress",
    "resolved",
    "closed",
)


def has_format_chars(value: str) -> bool:
    """Ky tu dinh dang Unicode (category Cf: zero-width U+200B,
    BOM U+FEFF, bidi override/isolate U+202E/U+2066...) — vo hinh
    hoac dao chieu hien thi, khong thuoc mat chu/cach doc tu vung.
    Lot vao cap tu thi tu nhin giong het nhung khac chuoi, ne kiem
    trung va tach dong/tien do."""
    return any(unicodedata.category(ch) == "Cf" for ch in value)


def strip_format_chars(value: str) -> str:
    """Loai ky tu Cf khoi khoa truy van (dan tu web/PDF) de khop
    ban sach da luu, va khoi khoa dedupe/scope_key de cung mot
    su kien/scope khong tach thanh hai khoa nhin giong het nhau;
    duong ghi noi dung tu thi chan han thay vi tu sua."""
    return "".join(
        ch for ch in value if unicodedata.category(ch) != "Cf"
    )


class ServiceBase:
    """Lớp nền: giữ session để commit/rollback sau mỗi thao tác ghi.

    Service chỉ đọc (Sync) không cần session nên không kế thừa lớp
    này. Catalog giữ session vì admin ghi kiến thức nền (Đ15).
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _commit(self) -> None:
        await self._session.commit()

    async def _rollback(self) -> None:
        await self._session.rollback()


def atomic(fn):
    """Decorator cho thao tác ghi: xong thì commit, lỗi thì rollback.

    Chỉ dùng cho method của lớp kế thừa ServiceBase.
    """

    @functools.wraps(fn)
    async def wrapper(self: ServiceBase, *args, **kwargs):
        # Manager duyệt từng mục: service đích chạy trong savepoint
        # của caller, chỉ flush; caller commit cả mục+audit nguyên tử.
        defer = bool(
            getattr(self._session, "info", {}).get(
                "manager_defer_commit"
            )
        )
        try:
            result = await fn(self, *args, **kwargs)
            if defer:
                await self._session.flush()
            else:
                await self._commit()
            return result
        except Exception:
            if not defer:
                await self._rollback()
            raise

    return wrapper
