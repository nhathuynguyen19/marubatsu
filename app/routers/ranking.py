"""Xếp hạng tiến độ thật — bỏ dữ liệu mẫu (Chủ tịch giao 11/12).

words = số từ mastery known, times = tổng reps. Sắp words giảm,
times giảm, username tăng. Công khai username/name; có Bearer thì
đánh dấu is_me và trả hạng của chính mình kể cả ngoài top.
"""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BeforeValidator

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.repositories.protocols.users import UserRepository
from app.schemas import (
    RankingAllOut,
    RankingEntryOut,
    RankingMeExtraOut,
    RankingOut,
    strip_enum,
)
from app.services.ranking import period_ranking
from app.services.ranking_cache import RANKING_CACHE

from .deps import get_optional_user_id, get_user_repository

router = APIRouter(tags=["ranking"])


async def _ranking_out(
    period: str,
    *,
    limit: int,
    me_id: UUID | None,
    users: UserRepository,
    session: AsyncSession,
) -> RankingOut:
    if period in ("week", "month"):
        data = await period_ranking(
            session, period=period, me_id=me_id, limit=limit
        )
        return RankingOut(
            period=period,
            entries=[
                RankingEntryOut(**{k: v for k, v in e.items()
                                   if k not in ("user_id",
                                                "ranking_public")})
                for e in data["entries"]
            ],
            me=(
                RankingEntryOut(**{k: v for k, v in data["me"].items()
                                   if k not in ("user_id",
                                                "ranking_public")})
                if data["me"] else None
            ),
            me_extra=(
                RankingMeExtraOut(**data["me_extra"])
                if data.get("me_extra") else None
            ),
            me_hidden=bool(data.get("me_hidden")),
        )
    # Guest không token: me null. Có token sai/hết hạn: 401 để
    # frontend refresh rồi gọi lại, không âm thầm coi như guest
    # làm is_me false và me null (Giám đốc báo 11/12).
    # Trọn đời: entries công khai qua cache sự kiện (TTL 20s,
    # invalidate khi chấm/sync/reset); me ngoài bảng công khai
    # (QA hoặc ngoài top đã cache) mới query riêng tươi.
    fetch_limit = max(limit, 1000)
    me_hidden_row = None
    rows = await RANKING_CACHE.get_or_load(
        f"lifetime:{fetch_limit}",
        lambda: users.ranking(limit=fetch_limit, include_user_id=None),
    )
    if me_id is not None and all(r["user_id"] != me_id for r in rows):
        fresh = await users.ranking(
            limit=fetch_limit, include_user_id=me_id
        )
        own = [r for r in fresh if r["user_id"] == me_id]
        if own and own[0].get("ranking_public") is False:
            # Đang ẩn: không chèn vào bảng công khai; me riêng ở dưới.
            me_hidden_row = own[0]
        elif own:
            # Hạng so với bảng công khai đã cache.
            greater = sum(
                1 for r in rows
                if (r["words"], r["times"])
                > (own[0]["words"], own[0]["times"])
            )
            rows = rows[:greater] + own + rows[greater:]
    entries = []
    me = None
    for idx, row in enumerate(rows):
        entry = RankingEntryOut(
            rank=idx + 1,
            username=row["username"],
            name=row["name"],
            words=row["words"],
            times=row["times"],
            updated_at=row.get("updated_at"),
            avatar_url=row.get("avatar_url"),
            is_me=me_id is not None and row["user_id"] == me_id,
        )
        if entry.is_me:
            me = entry
        if idx < limit:
            entries.append(entry)
    if me_hidden_row is not None:
        greater = sum(
            1 for r in rows
            if (r["words"], r["times"])
            > (me_hidden_row["words"], me_hidden_row["times"])
        )
        me = RankingEntryOut(
            rank=greater + 1,
            username=me_hidden_row["username"],
            name=me_hidden_row["name"],
            words=me_hidden_row["words"],
            times=me_hidden_row["times"],
            updated_at=me_hidden_row.get("updated_at"),
            avatar_url=me_hidden_row.get("avatar_url"),
            is_me=True,
        )
    return RankingOut(
        period="lifetime", entries=entries, me=me,
        me_hidden=me_hidden_row is not None,
    )


@router.get("/ranking/data", response_model=RankingOut | RankingAllOut)
async def get_ranking(
    # Audit đợt 5: frontend dùng limit=100; trần 200 đủ hiển thị,
    # không serialize 2000 dòng x3 kỳ mỗi request spam.
    limit: int = Query(100, ge=1, le=200),
    period: Annotated[
        str,
        Query(pattern="^(week|month|lifetime|all)$"),
        BeforeValidator(strip_enum),
    ] = "week",
    me_id: UUID | None = Depends(get_optional_user_id),
    users: UserRepository = Depends(get_user_repository),
    session: AsyncSession = Depends(get_session),
):
    # period=all: mot request tra ca ba ky de trang tai mot lan khi
    # mo, chuyen ky dung cache client (Chu tich chot 13/12). Tuan tu
    # tren cung session, moi ky van qua cache su kien backend.
    if period == "all":
        return RankingAllOut(
            week=await _ranking_out(
                "week", limit=limit, me_id=me_id, users=users,
                session=session),
            month=await _ranking_out(
                "month", limit=limit, me_id=me_id, users=users,
                session=session),
            lifetime=await _ranking_out(
                "lifetime", limit=limit, me_id=me_id, users=users,
                session=session),
        )
    return await _ranking_out(
        period, limit=limit, me_id=me_id, users=users, session=session)
