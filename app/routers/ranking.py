"""Xếp hạng tiến độ thật — bỏ dữ liệu mẫu (Chủ tịch giao 11/12).

words = số từ mastery known, times = tổng reps. Sắp words giảm,
times giảm, username tăng. Công khai username/name; có Bearer thì
đánh dấu is_me và trả hạng của chính mình kể cả ngoài top.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Header

from app.repositories.protocols.users import UserRepository
from app.schemas import RankingEntryOut, RankingOut
from app.services.auth import AuthService

from .deps import get_auth_service, get_user_repository

router = APIRouter(tags=["ranking"])


@router.get("/ranking/data", response_model=RankingOut)
async def get_ranking(
    limit: int = 100,
    authorization: str | None = Header(default=None),
    users: UserRepository = Depends(get_user_repository),
    auth: AuthService = Depends(get_auth_service),
):
    rows = await users.ranking(limit=max(limit, 1000))
    me_id = None
    if authorization and authorization.lower().startswith("bearer "):
        try:
            claims = auth.decode_access_token(token=authorization[7:])
            me_id = claims.user_id
        except Exception:
            me_id = None
    entries = []
    me = None
    for idx, row in enumerate(rows):
        entry = RankingEntryOut(
            rank=idx + 1,
            username=row["username"],
            name=row["name"],
            words=row["words"],
            times=row["times"],
            is_me=me_id is not None and row["user_id"] == me_id,
        )
        if entry.is_me:
            me = entry
        if idx < limit:
            entries.append(entry)
    return RankingOut(entries=entries, me=me)
