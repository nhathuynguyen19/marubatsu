"""Bản cài đặt Postgres chung cho mọi repository.

``PostgresEntityRepository[T]`` cài đặt ``EntityRepository[T]`` bằng
SQLAlchemy 2.0 async (``AsyncSession`` + ``select``). Mỗi repository
cụ thể chỉ cần kế thừa lớp này + Protocol của nó rồi thêm các hàm
tìm theo nghiệp vụ truy vấn (vd ``get_by_email``).

Quy tắc áp dụng ở đây (không phải business):
- Đọc mặc định lọc ``is_deleted = false`` (+ ``is_activated = true``
  nếu bảng có cột đó) — tự nhận biết cột qua model, không hard-code
  theo từng bảng (§3.7 của 02-database-v2.md).
- ``delete`` xóa theo cờ của bảng; ``hard_delete`` xóa vật lý.
- KHÔNG commit — service mới commit (xem ``app.db.get_session``).

Cần ``from __future__ import annotations`` vì method ``list`` trùng
tên builtin ``list`` — không có nó, chú thích ``list[T]`` ở các
method sau sẽ trỏ nhầm vào method ``list`` thay vì builtin.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Generic

import sqlalchemy as sa
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute, selectinload

from app.models import Base
from app.repositories.protocols.common import EntityId, Include, T


class PostgresEntityRepository(Generic[T]):
    """Bản cài đặt Postgres cho một entity ``model``."""

    def __init__(self, session: AsyncSession, model: type[T]) -> None:
        self._session = session
        self._model = model

    # -- Bộ lọc hiển thị (§3.7) --------------------------------------

    def _visibility_filters(
        self,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[Any]:
        """Điều kiện loại hàng đã xóa/tắt — chỉ thêm khi bảng có cột.

        Q2 cache server (V10): ``only_public=True`` thì chỉ lấy dòng
        công khai (``is_public = true``) — chỉ thêm khi bảng có cột
        (bảng Kho); mặc định False để admin vẫn thấy dòng nháp.
        """
        filters: list[Any] = []
        if hasattr(self._model, "is_deleted") and not include_deleted:
            filters.append(self._model.is_deleted.is_(False))
        if hasattr(self._model, "is_activated") and not include_inactive:
            filters.append(self._model.is_activated.is_(True))
        if only_public and hasattr(self._model, "is_public"):
            filters.append(self._model.is_public.is_(True))
        return filters

    def _pk_filter(self, entity_id: EntityId) -> Any:
        """Điều kiện khóa chính — nhận giá trị đơn hoặc tuple
        (bảng khóa tổ hợp như user_study_state, các bảng nối)."""
        pk_cols = list(self._model.__table__.primary_key.columns)
        values = entity_id if isinstance(entity_id, tuple) else (entity_id,)
        if len(values) != len(pk_cols):
            raise ValueError(
                f"{self._model.__tablename__}: khóa chính cần "
                f"{len(pk_cols)} giá trị, nhận {len(values)}"
            )
        return sa.and_(*[col == val for col, val in zip(pk_cols, values)])

    def _pk_order(self) -> list[Any]:
        return list(self._model.__table__.primary_key.columns)

    def _options(self, relationships: tuple[Include, ...]) -> list[Any]:
        """Chuẩn hóa quan hệ nạp kèm: tên ('occurrences') hoặc thuộc
        tính (Word.occurrences) đều được."""
        options: list[Any] = []
        for rel in relationships:
            attr = getattr(self._model, rel) if isinstance(rel, str) else rel
            options.append(selectinload(attr))
        return options

    async def _version_stats(
        self, timestamp_expr, *, only_public: bool = False
    ) -> tuple[datetime | None, int]:
        """COUNT + MAX tổng hợp cho cache-delta (GET /sync/version):
        (timestamp thay đổi mới nhất, số dòng visible).

        MAX tính trên MỌI dòng (kể cả đã xóa mềm / đã tắt): xóa
        mềm là một thay đổi đã đóng dấu `edited_at` nên phải làm
        version nhích để client kiểm version thấy đổi mà gọi delta
        lấy `deleted_word_ids` — nếu MAX chỉ tính trên dòng visible
        thì xóa mềm không nhích version và client sẽ không bao giờ
        gọi delta (đã kiểm chứng: xóa mềm từ xong version vẫn đứng
        yên ở mốc cũ). COUNT chỉ đếm dòng visible — giống `list`
        mặc định. Trả None khi chưa có timestamp nào (service đổi
        thành epoch 1970).

        Q2 cache server (V10): ``only_public=True`` thì MAX + COUNT
        chỉ tính trên dòng công khai — sửa dòng nháp không làm
        version nhích, COUNT khớp số dòng trong /catalog/full.
        MAX vẫn tính cả dòng công khai đã xóa mềm (xóa mềm từ công
        khai phải nhích version để client lấy `deleted_word_ids`).

        Perf (11/12): MAX + COUNT gộp chung 1 SELECT bằng
        ``FILTER (WHERE ...)`` — 1 round-trip + 1 lần quét bảng thay
        vì 2 câu riêng. Ngữ nghĩa giữ nguyên: MAX lọc theo
        ``is_public`` (khi ``only_public``), COUNT lọc theo
        ``_visibility_filters`` — 2 tập lọc khác nhau nên không gộp
        chung WHERE được, phải dùng FILTER riêng cho từng aggregate.
        """
        max_filters: list[Any] = []
        if only_public and hasattr(self._model, "is_public"):
            max_filters.append(self._model.is_public.is_(True))
        count_filters = self._visibility_filters(
            include_deleted=False,
            include_inactive=False,
            only_public=only_public,
        )
        max_agg = func.max(timestamp_expr)
        if max_filters:
            max_agg = max_agg.filter(*max_filters)
        count_agg = func.count()
        if count_filters:
            count_agg = count_agg.filter(*count_filters)
        stmt = select(max_agg, count_agg).select_from(self._model)
        row = (await self._session.execute(stmt)).one()
        return row[0], row[1]

    async def _managed(self, entity: T) -> T:
        """Đưa entity về trạng thái được session quản lý."""
        return await self._session.merge(entity)

    # -- CRUD chung ---------------------------------------------------

    async def get_by_id(
        self,
        entity_id: EntityId,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
        for_update: bool = False,
    ) -> T | None:
        stmt = (
            select(self._model)
            .where(self._pk_filter(entity_id))
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                    only_public=only_public,
                )
            )
        )
        if for_update:
            stmt = stmt.with_for_update().execution_options(
                populate_existing=True)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def list(
        self,
        *,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[T]:
        stmt = (
            select(self._model)
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                    only_public=only_public,
                )
            )
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def get_many_by_ids(
        self,
        entity_ids: list[EntityId],
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
        only_public: bool = False,
    ) -> list[T]:
        if not entity_ids:
            return []
        pk_cols = list(self._model.__table__.primary_key.columns)
        if len(pk_cols) != 1:
            raise ValueError(
                f"{self._model.__tablename__}: get_many_by_ids chỉ "
                "dùng cho khóa chính 1 cột"
            )
        stmt = (
            select(self._model)
            .where(pk_cols[0].in_(entity_ids))
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                    only_public=only_public,
                )
            )
        )
        return list((await self._session.execute(stmt)).scalars().all())

    async def add(self, entity: T) -> T:
        self._session.add(entity)
        await self._session.flush()
        return entity

    async def add_range(self, entities: list[T]) -> list[T]:
        self._session.add_all(entities)
        await self._session.flush()
        return entities

    async def update_range(self, entities: list[T]) -> list[T]:
        managed = [await self._managed(entity) for entity in entities]
        await self._session.flush()
        return managed

    async def update(self, entity: T) -> T:
        managed = await self._managed(entity)
        await self._session.flush()
        return managed

    async def delete(self, entity: T) -> None:
        """Xóa theo cờ của bảng (§3.7): xem ``CommonRepository.delete``."""
        managed = await self._managed(entity)
        if hasattr(self._model, "is_deleted"):
            # Chỉ đặt cờ xóa — KHÔNG động vào is_activated: một hàng
            # đang tắt (vd khóa đang ẩn) mà bị xóa rồi khôi phục thì
            # vẫn phải tắt. Việc tắt kèm khi xóa tài khoản (§5.2) là
            # trách nhiệm của service, không phải repository chung.
            managed.is_deleted = True  # type: ignore[attr-defined]
        elif hasattr(self._model, "is_activated"):
            # Bảng chỉ có is_activated (hiện không còn bảng nào như
            # vậy sau Đ24 — bỏ override): chỉ tắt, KHÔNG xóa dòng.
            managed.is_activated = False  # type: ignore[attr-defined]
        else:
            await self._session.delete(managed)
        await self._session.flush()

    async def hard_delete(self, entity: T) -> None:
        managed = await self._managed(entity)
        await self._session.delete(managed)
        await self._session.flush()

    async def restore(self, entity: T) -> T:
        managed = await self._managed(entity)
        if hasattr(self._model, "is_deleted"):
            managed.is_deleted = False  # type: ignore[attr-defined]
        # KHÔNG động vào is_activated: hàng đang tắt thì khôi phục
        # xong vẫn tắt (xem ghi chú ở delete).
        await self._session.flush()
        return managed

    async def count(
        self,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> int:
        stmt = select(func.count()).select_from(self._model).where(
            *self._visibility_filters(
                include_deleted=include_deleted,
                include_inactive=include_inactive,
            )
        )
        return (await self._session.execute(stmt)).scalar_one()

    async def exists(
        self,
        entity_id: EntityId,
        *,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> bool:
        return (
            await self.get_by_id(
                entity_id,
                include_deleted=include_deleted,
                include_inactive=include_inactive,
            )
            is not None
        )

    # -- Nạp kèm ------------------------------------------------------

    async def get_by_id_with_includes(
        self,
        entity_id: EntityId,
        *relationships: Include,
        include_deleted: bool = False,
        include_inactive: bool = False,
        for_update: bool = False,
    ) -> T | None:
        stmt = (
            select(self._model)
            .options(*self._options(relationships))
            .where(self._pk_filter(entity_id))
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                )
            )
        )
        if for_update:
            # Chỉ khóa dòng chính, không khóa dòng quan hệ nạp kèm.
            stmt = stmt.with_for_update(
                of=self._model).execution_options(
                populate_existing=True)
        return (await self._session.execute(stmt)).scalar_one_or_none()

    async def get_list_with_includes(
        self,
        *relationships: Include,
        offset: int = 0,
        limit: int = 100,
        include_deleted: bool = False,
        include_inactive: bool = False,
    ) -> list[T]:
        stmt = (
            select(self._model)
            .options(*self._options(relationships))
            .where(
                *self._visibility_filters(
                    include_deleted=include_deleted,
                    include_inactive=include_inactive,
                )
            )
            .order_by(*self._pk_order())
            .offset(offset)
            .limit(limit)
        )
        return list((await self._session.execute(stmt)).scalars().all())


__all__ = ["PostgresEntityRepository"]
