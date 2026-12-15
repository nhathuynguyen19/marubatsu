"""Protocol chung cho mọi repository — quy ước chốt với anh Huy (Slib C#).

- Python dùng ``typing.Protocol``, KHÔNG tiền tố ``I``.
- ``ICommonRepository<T>`` → ``CommonRepository[T]`` (CRUD chung).
- ``IEntityRepository<T>`` → ``EntityRepository[T]`` (thêm nạp kèm
  quan hệ + thêm hàng loạt).
- Mọi method đều async. Repository KHÔNG commit — chỉ thêm/sửa/xóa
  trên session, service mới commit (xem ``app.db.get_session``).
- Quy tắc đọc (§3.7 của 02-database-v2.md): mặc định loại hàng
  ``is_deleted = true`` (+ ``is_activated = false`` với bảng có cột
  đó); muốn lấy cả thì truyền ``include_deleted`` / ``include_inactive``.
"""

from __future__ import annotations

from typing import Any, Protocol, TypeVar
from uuid import UUID

from sqlalchemy.orm import InstrumentedAttribute

from app.models import Base

T = TypeVar("T", bound=Base)

# Quan hệ nạp kèm: truyền tên quan hệ ("occurrences") hoặc thuộc tính
# (Word.occurrences) — bản cài đặt tự chuẩn hóa cả hai dạng.
Include = str | InstrumentedAttribute[Any]

# Khóa chính: UUID/str với bảng 1 cột, tuple với bảng khóa tổ hợp
# (vd user_study_state, các bảng nối).
EntityId = UUID | str | tuple[Any, ...]


class CommonRepository(Protocol[T]):
    """CRUD chung cho một entity — mọi repository đều có."""

    async def get_by_id(
        self,
        entity_id: EntityId,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
        for_update: bool = False,
    ) -> T | None:
        """Lấy 1 dòng theo khóa chính (mặc định loại hàng đã xóa/tắt).

        ``for_update=True`` khóa dòng (SELECT ... FOR UPDATE +
        nạp lại trạng thái người thắng) cho đường ghi kiểm-trước-
        ghi-sau, tuần tự hóa hai lượt song song trên cùng dòng.

        Q2 cache server (V10): ``only_public=True`` thì chỉ lấy dòng
        công khai (``is_public = true``) — chỉ áp cho bảng Kho có cột
        đó; mặc định False để admin vẫn thấy dòng nháp."""
        ...

    async def get_many_by_ids(
        self,
        entity_ids: list[EntityId],
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[T]:
        """Lấy nhiều dòng theo danh sách khóa chính trong 1 query
        (cùng bộ lọc hiển thị như ``get_by_id``; id không tồn tại/
        bị lọc thì vắng mặt trong kết quả, không lỗi). Danh sách
        rỗng trả [] không chạm DB."""
        ...

    async def list(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[T]:
        """Liệt kê theo thứ tự khóa chính (phân trang offset/limit).

        Q2 cache server (V10): ``only_public=True`` thì chỉ lấy dòng
        công khai (``is_public = true``)."""
        ...

    async def add(self, entity: T) -> T:
        """Thêm 1 dòng (flush để lấy khóa chính, CHƯA commit)."""
        ...

    async def update(self, entity: T) -> T:
        """Cập nhật 1 dòng đã tách khỏi session (merge + flush)."""
        ...

    async def delete(self, entity: T) -> None:
        """Xóa theo đúng cờ của bảng (§3.7): có ``is_deleted`` thì chỉ
        đặt cờ đó (KHÔNG động vào ``is_activated`` — hàng đang tắt
        mà bị xóa rồi khôi phục thì vẫn phải tắt; việc tắt kèm khi
        xóa tài khoản, §5.2, là của service); chỉ có ``is_activated``
        (hiện không còn bảng nào như vậy sau Đ24 — bỏ override) thì
        đặt false — KHÔNG xóa dòng; không có cờ nào thì xóa vật lý."""
        ...

    async def hard_delete(self, entity: T) -> None:
        """Xóa vật lý dòng, bất kể bảng có cờ hay không."""
        ...

    async def restore(self, entity: T) -> T:
        """Khôi phục hàng đã xóa mềm (``is_deleted = false``);
        KHÔNG đổi ``is_activated`` — hàng đang tắt thì khôi phục
        xong vẫn tắt. Bảng không cờ thì giữ nguyên dòng rồi trả về."""
        ...

    async def count(
        self,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> int:
        """Đếm dòng (cùng bộ lọc hiển thị như ``list``)."""
        ...

    async def exists(
        self,
        entity_id: EntityId,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> bool:
        """Kiểm tra dòng có tồn tại theo khóa chính hay không."""
        ...


class EntityRepository(CommonRepository[T], Protocol[T]):
    """Repository đầy đủ cho một entity — thêm nạp kèm + thêm loạt."""

    async def get_by_id_with_includes(
        self,
        entity_id: EntityId,
        *relationships: Include,
        include_deleted: bool = False,
        include_inactive: bool = False,
        for_update: bool = False,
    ) -> T | None:
        """Như ``get_by_id`` nhưng nạp kèm các quan hệ truyền vào.

        ``for_update=True`` khóa dòng chính (FOR UPDATE +
        populate_existing) như ``get_by_id``.
        """
        ...

    async def get_list_with_includes(
        self,
        *relationships: Include,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[T]:
        """Như ``list`` nhưng nạp kèm các quan hệ truyền vào."""
        ...

    async def add_range(self, entities: list[T]) -> list[T]:
        """Thêm nhiều dòng một lúc (flush một lần, CHƯA commit)."""
        ...

    async def update_range(self, entities: list[T]) -> list[T]:
        """Cập nhật nhiều dòng một lúc (merge + flush một lần,
        CHƯA commit)."""
        ...
