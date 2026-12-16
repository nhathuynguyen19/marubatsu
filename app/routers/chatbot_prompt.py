"""API system prompt chatbot: Admin sửa versioned, chat lấy active.

Nháp/lịch sử chỉ admin. Endpoint active là đường chatbot phía trình
duyệt lấy bản đang kích hoạt để gọi provider bằng key người dùng;
không trả nháp/lịch sử và không ghi nội dung prompt vào log.
Chủ tịch chốt 09:12 16/12/2026: guest không bật được chatbot —
endpoint active bắt đăng nhập (role đọc tươi từ DB), trả kèm
viewer{role,timeline} để client chỉ hiện timeline thinking/output
trung gian/tool cho manager/admin; user thường chỉ output cuối.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Header, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.chatbot_prompt import PROMPT_MAX_CHARS, PROMPT_MIN_CHARS
from app.db import get_session
from app.http_etag import if_none_match_matches
from app.services import chatbot_prompt as svc
from app.services.auth import AccessClaims
from .deps import get_current_user_fresh, require_admin

router = APIRouter(tags=["chatbot-prompt"])


class PromptDraftIn(BaseModel):
    content: str = Field(min_length=1, max_length=PROMPT_MAX_CHARS + 1000)
    label: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=500)


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


@router.get("/admin/chatbot-prompt")
async def admin_get_chatbot_prompt(
    claims: AccessClaims = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    rows = await svc.list_versions(session)
    active = next((r for r in rows if r.status == "active"), None)
    return {
        "active": (
            svc.serialize(active, include_content=True)
            if active else svc.default_payload()
        ),
        "versions": [
            svc.serialize(r, include_content=True) for r in rows
        ],
        "limits": {
            "min_chars": PROMPT_MIN_CHARS,
            "max_chars": PROMPT_MAX_CHARS,
        },
    }


@router.post("/admin/chatbot-prompt/drafts", status_code=201)
async def admin_create_chatbot_prompt_draft(
    body: PromptDraftIn,
    request: Request,
    claims: AccessClaims = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    row = await svc.create_draft(
        session, content=body.content, label=body.label,
        note=body.note, actor_id=claims.user_id, ip=_ip(request),
    )
    return svc.serialize(row, include_content=True)


@router.post("/admin/chatbot-prompt/versions/{version_id}/activate")
async def admin_activate_chatbot_prompt(
    version_id: UUID,
    request: Request,
    claims: AccessClaims = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    row = await svc.activate_version(
        session, version_id=version_id,
        actor_id=claims.user_id, ip=_ip(request),
    )
    return svc.serialize(row, include_content=True)


@router.post("/admin/chatbot-prompt/restore-default")
async def admin_restore_default_chatbot_prompt(
    request: Request,
    claims: AccessClaims = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
):
    row = await svc.restore_default(
        session, actor_id=claims.user_id, ip=_ip(request),
    )
    return svc.serialize(row, include_content=True)


@router.get("/chatbot/prompt")
async def get_active_chatbot_prompt(
    response: Response,
    if_none_match: str | None = Header(default=None),
    user=Depends(get_current_user_fresh),
    session: AsyncSession = Depends(get_session),
):
    # Guest/token giả/tài khoản xóa/khóa bị chặn ở dependency
    # (401/423) trước khi chạm payload: không lách bằng sửa UI
    # hay gọi thẳng API. Role đọc tươi từ DB nên hạ quyền có
    # hiệu lực ngay cả khi JWT/cache còn role cũ.
    payload = dict(await svc.get_active_payload(session))
    role = getattr(user, "role", None) or "user"
    payload["viewer"] = {
        "role": role,
        "timeline": role in ("manager", "admin"),
    }
    # ETag kèm role: manager bị hạ xuống user thì If-None-Match cũ
    # không khớp, client không giữ viewer.timeline=true trong cache.
    etag = f'"{payload["sha256"]}-{role}"'
    response.headers["ETag"] = etag
    response.headers["Cache-Control"] = "private, max-age=0, must-revalidate"
    if if_none_match_matches(if_none_match, etag):
        return Response(status_code=304, headers={
            "ETag": etag,
            "Cache-Control": "private, max-age=0, must-revalidate",
        })
    return payload
