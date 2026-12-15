"""Router Feedback — gửi/xem/xử lý phản hồi (bảng feedbacks, V4).

- POST /feedback: user đã đăng nhập gửi phản hồi mới (201).
- GET /feedback/mine: feedback của chính mình, mới nhất trước.
- GET /feedback: chỉ admin — tất cả, mới nhất trước, lọc theo
  status/type/user_id, phân trang offset/limit.
- GET /feedback/{id}: admin hoặc chính người gửi; người khác 403.
- PATCH /feedback/{id}: chỉ admin — đổi status và/hoặc admin_reply.
- Không có endpoint xóa (anh không yêu cầu).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request

from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import User
from app.services.audit import record_audit
from app.rate_limit import limiter
from app.schemas import (
    FeedbackCreateIn,
    FeedbackOut,
    FeedbackUpdateIn,
)
from app.services.auth import AccessClaims
from app.services.errors import NotFoundError
from app.services.feedback import FeedbackService
from app.services.errors import ForbiddenError
from app.services.manager_security import (
    MANAGEMENT_COOKIE,
    ManagerSecurityService,
)
from .deps import (
    get_current_user,
    get_current_user_fresh,
    get_feedback_service,
    get_optional_user_id,
    require_admin,
)


async def _require_feedback_manager(request, user, session):
    """Manager/Admin + phiên quản lý; response che email/user_id."""
    if user.role not in ("manager", "admin"):
        raise ForbiddenError("Chỉ Manager/Admin xem góp ý.")
    await ManagerSecurityService(session).current_session(
        user, request.cookies.get(MANAGEMENT_COOKIE)
    )
    return user

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackOut, status_code=201)
@limiter.limit("5/hour")
async def create_feedback(
    request: Request,
    body: FeedbackCreateIn,
    user_id: UUID | None = Depends(get_optional_user_id),
    service: FeedbackService = Depends(get_feedback_service),
):
    # Guest gửi được góp ý, user_id NULL; đăng nhập thì gắn tài khoản.
    return await service.create_feedback(
        user_id, type=body.type, content=body.content, page=body.page,
        context_type=body.context_type, context_id=body.context_id,
        client_key=(
            request.client.host if request.client else None
        ),
    )


@router.get("/mine", response_model=list[FeedbackOut])
async def list_mine(
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(100, ge=1, le=2000),
    user: User = Depends(get_current_user),
    service: FeedbackService = Depends(get_feedback_service),
):
    return await service.list_mine(user.id, offset=offset, limit=limit)


@router.get("", response_model=list[FeedbackOut])
async def list_all(
    request: Request,
    status: str | None = Query(None, max_length=50),
    type: str | None = Query(None, max_length=50),
    user_id: UUID | None = None,
    page: str | None = Query(None, max_length=255),
    context_type: str | None = Query(None, max_length=50),
    context_id: str | None = Query(None, max_length=255),
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(100, ge=1, le=2000),
    user: User = Depends(get_current_user_fresh),
    service: FeedbackService = Depends(get_feedback_service),
    session: AsyncSession = Depends(get_session),
):
    await _require_feedback_manager(request, user, session)
    rows = await service.list_all(
        status=status,
        type=type,
        user_id=user_id,
        page=page,
        context_type=context_type,
        context_id=context_id,
        offset=offset,
        limit=limit,
    )
    # Che định danh bằng bản sao: Manager không xem user_id/email,
    # không sửa dòng gốc trong session/store.
    return [
        FeedbackOut(
            id=row.id, user_id=None, type=row.type,
            content=row.content, status=row.status, page=row.page,
            context_type=row.context_type,
            context_id=row.context_id,
            admin_reply=row.admin_reply,
            reply_visibility=getattr(row, "reply_visibility", None),
            reply_withdrawn=(
                getattr(row, "reply_withdrawn_at", None) is not None
            ),
            created_at=row.created_at, updated_at=row.updated_at,
        )
        for row in rows
    ]


@router.get("/{feedback_id}", response_model=FeedbackOut)
async def get_feedback(
    feedback_id: UUID,
    user: User = Depends(get_current_user),
    service: FeedbackService = Depends(get_feedback_service),
):
    return await service.get_feedback(
        feedback_id,
        user_id=user.id,
        is_admin=(user.role == "admin"),
    )


@router.patch("/{feedback_id}", response_model=FeedbackOut)
async def update_feedback(
    feedback_id: UUID,
    body: FeedbackUpdateIn,
    request: Request,
    user: User = Depends(get_current_user_fresh),
    service: FeedbackService = Depends(get_feedback_service),
    session: AsyncSession = Depends(get_session),
):
    await _require_feedback_manager(request, user, session)
    fields = body.model_dump(exclude_unset=True)
    # Alias UI Manager: reply -> admin_reply, is_resolved -> status.
    if "reply" in fields:
        fields["admin_reply"] = fields.pop("reply")
    if fields.pop("is_resolved", None):
        fields.setdefault("status", "resolved")
    row = await service.update_feedback(
        feedback_id, is_admin=True,
        actor_id=user.id, actor_role=user.role, **fields
    )
    if "admin_reply" in fields:
        row.reply_author_id = user.id
    await record_audit(session, actor_id=user.id, action='manager.feedback.update', target_type='feedback', target_id=feedback_id, summary={'fields': sorted(fields.keys()), 'visibility': getattr(row, 'reply_visibility', None)})
    return FeedbackOut(
        id=row.id, user_id=None, type=row.type,
        content=row.content, status=row.status, page=row.page,
        context_type=row.context_type, context_id=row.context_id,
        admin_reply=row.admin_reply,
        reply_visibility=getattr(row, "reply_visibility", None),
        reply_withdrawn=(
            getattr(row, "reply_withdrawn_at", None) is not None
        ),
        created_at=row.created_at, updated_at=row.updated_at,
    )
