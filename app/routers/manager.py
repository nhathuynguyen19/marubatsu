"""Router Manager/Admin — nháp duyệt, góp ý, role, 2FA step-up.

Đăng nhập/học không 2FA; mọi endpoint ở đây (trừ enrollment/
step-up mở phiên) cần phiên quản lý. Response không email.
"""


from typing import Annotated

from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.models import ContentDraftItem, User
from app.services.errors import ForbiddenError, NotFoundError
from app.services.manager import ManagerService
from app.services.manager_content import ManagerContentService, is_sensitive
from app.services.manager_security import (
    MANAGEMENT_COOKIE,
    TRUSTED_COOKIE,
    ManagerSecurityService,
)
from .deps import (
    get_catalog_service,
    get_current_user_fresh,
    get_word_service,
    require_permission,
)

router = APIRouter(prefix="/manager", tags=["manager"])


class CodeIn(BaseModel):
    code: str = Field(max_length=32)


class StepUpIn(BaseModel):
    code: str = Field(max_length=32)
    remember_device: bool = False
    device_label: str | None = Field(default=None, max_length=100)


class DraftItemIn(BaseModel):
    content_type: str = Field(max_length=20)
    operation: str = Field(max_length=20)
    target_id: str | None = Field(default=None, max_length=64)
    payload: dict = {}
    depends_on_item_index: int | None = None


class DraftIn(BaseModel):
    title: str = Field(max_length=200)
    items: list[DraftItemIn] = Field(max_length=50)


class DraftPatchIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    items: list[DraftItemIn] = Field(max_length=50)


class ReviewIn(BaseModel):
    reason: str | None = Field(default=None, max_length=2000)


class DirectIn(BaseModel):
    payload: dict = {}
    reason: str | None = Field(default=None, max_length=500)


class ReplyIn(BaseModel):
    reply: str = Field(max_length=5000)


class FeedbackStatusIn(BaseModel):
    status: str = Field(max_length=20)
    reason: str = Field(max_length=500)


class ReasonIn(BaseModel):
    reason: str = Field(max_length=500)


class RoleChangeIn(BaseModel):
    reason: str = Field(max_length=500)
    confirm: bool = False
    expected_role_version: int | None = None


def _manager_service(session, catalog, words) -> ManagerService:
    return ManagerService(
        session,
        content=ManagerContentService(
            session, words=words, catalog=catalog
        ),
    )


def _set_cookies(response: Response, request: Request, result: dict):
    secure = (
        request.url.scheme == "https"
        or settings.app_env.lower() in ("production", "prod")
    )
    response.set_cookie(
        MANAGEMENT_COOKIE, result["session_token"],
        httponly=True, secure=secure, samesite="strict", path="/",
        max_age=8 * 3600,
    )
    if result.get("trusted_token"):
        # Không max_age: nhớ tới đăng xuất máy đó/thu hồi role.
        # Path=/ như cookie phiên: UI thật gọi alias /admin/session
        # để máy tin cậy tự mở phiên, path=/manager thì trình duyệt
        # không gửi cookie tới /admin/* (QA tích hợp thật 15/12/2026).
        response.set_cookie(
            TRUSTED_COOKIE, result["trusted_token"],
            httponly=True, secure=secure, samesite="strict",
            path="/",
        )


def _session_out(row) -> dict:
    return {
        "role": row.role_snapshot,
        "via_trusted_device": row.via_trusted_device,
        "last_step_up_at": row.last_step_up_at,
        "absolute_expires_at": row.absolute_expires_at,
    }


# -- 2FA / phiên / máy tin cậy -------------------------------------------

@router.get("/2fa/status")
async def totp_status(
    user: User = Depends(get_current_user_fresh),
    session: AsyncSession = Depends(get_session),
):
    if user.role not in ("manager", "admin"):
        raise ForbiddenError("Tài khoản không có quyền quản lý.")
    return await ManagerSecurityService(session).status(user)


@router.post("/2fa/enroll/start")
async def enroll_start(
    user: User = Depends(get_current_user_fresh),
    session: AsyncSession = Depends(get_session),
):
    return await ManagerSecurityService(session).enroll_start(user)


@router.post("/2fa/enroll/confirm")
async def enroll_confirm(
    body: CodeIn,
    user: User = Depends(get_current_user_fresh),
    session: AsyncSession = Depends(get_session),
):
    return await ManagerSecurityService(session).enroll_confirm(
        user, body.code
    )


@router.post("/2fa/recovery/regenerate")
async def recovery_regenerate(
    body: CodeIn,
    request: Request,
    user: User = Depends(
        require_permission("content.draft.read_all_masked")
    ),
    session: AsyncSession = Depends(get_session),
):
    return await ManagerSecurityService(session).regenerate_recovery(
        user, body.code
    )


@router.post("/2fa/reset/{user_id}")
async def reset_totp(
    user_id: UUID,
    body: ReasonIn,
    admin: User = Depends(
        require_permission("role.manager.grant", sensitive=True)
    ),
    session: AsyncSession = Depends(get_session),
):
    await ManagerSecurityService(session).reset_totp(
        admin, user_id, body.reason
    )
    return {"ok": True}


@router.post("/session/step-up")
async def step_up(
    body: StepUpIn,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user_fresh),
    session: AsyncSession = Depends(get_session),
):
    result = await ManagerSecurityService(session).step_up(
        user, body.code, remember_device=body.remember_device,
        device_label=body.device_label,
    )
    _set_cookies(response, request, result)
    return {"ok": True, "session": _session_out(result["session"])}


@router.post("/session/trusted")
async def open_trusted(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user_fresh),
    session: AsyncSession = Depends(get_session),
):
    result = await ManagerSecurityService(session).open_via_trusted(
        user, request.cookies.get(TRUSTED_COOKIE)
    )
    _set_cookies(response, request, result)
    return {"ok": True, "session": _session_out(result["session"])}


@router.post("/session/confirm")
async def confirm_sensitive(
    body: CodeIn,
    request: Request,
    user: User = Depends(get_current_user_fresh),
    session: AsyncSession = Depends(get_session),
):
    row = await ManagerSecurityService(session).confirm_sensitive(
        user, request.cookies.get(MANAGEMENT_COOKIE), body.code
    )
    return {"ok": True, "session": _session_out(row)}


@router.get("/session")
async def current_session(
    request: Request,
    user: User = Depends(get_current_user_fresh),
    session: AsyncSession = Depends(get_session),
):
    row = await ManagerSecurityService(session).current_session(
        user, request.cookies.get(MANAGEMENT_COOKIE)
    )
    return {"ok": True, "session": _session_out(row)}


@router.delete("/session")
async def close_session(
    request: Request,
    response: Response,
    forget_device: bool = Query(False),
    user: User = Depends(get_current_user_fresh),
    session: AsyncSession = Depends(get_session),
):
    await ManagerSecurityService(session).close_session(
        user, request.cookies.get(MANAGEMENT_COOKIE),
        forget_device=forget_device,
        trusted_raw=request.cookies.get(TRUSTED_COOKIE),
    )
    response.delete_cookie(MANAGEMENT_COOKIE, path="/")
    if forget_device:
        response.delete_cookie(TRUSTED_COOKIE, path="/manager")
    return {"ok": True}


@router.get("/trusted-devices")
async def list_trusted_devices(
    user: User = Depends(
        require_permission("content.draft.read_all_masked")
    ),
    session: AsyncSession = Depends(get_session),
):
    rows = await ManagerSecurityService(session).list_trusted_devices(user)
    return {"trusted_devices": rows}


@router.delete("/trusted-devices/{device_id}")
async def revoke_trusted_device(
    device_id: UUID,
    user: User = Depends(
        require_permission("content.draft.read_all_masked")
    ),
    session: AsyncSession = Depends(get_session),
):
    await ManagerSecurityService(session).revoke_trusted_device(
        user, device_id
    )
    return {"ok": True}


@router.delete("/trusted-devices")
async def revoke_all_trusted_devices(
    user: User = Depends(
        require_permission("content.draft.read_all_masked")
    ),
    session: AsyncSession = Depends(get_session),
):
    await ManagerSecurityService(session).revoke_all_trusted_devices(user)
    return {"ok": True}


# -- nội dung đọc (gồm đã xóa mềm) -----------------------------------------

@router.get("/content/{content_type}/{target_id}")
async def read_content(
    content_type: Annotated[str, Path(max_length=20)],
    target_id: Annotated[str, Path(max_length=64)],
    user: User = Depends(
        require_permission("content.draft.read_all_masked")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    content = ManagerContentService(
        session, words=words, catalog=catalog
    )
    snapshot = await content.snapshot(content_type, target_id)
    return {"content_type": content_type, "snapshot": snapshot}


# -- nháp -------------------------------------------------------------------

@router.post("/drafts", status_code=201)
async def create_draft(
    body: DraftIn,
    user: User = Depends(
        require_permission("content.draft.edit_own")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.create_draft(
        user, body.title, [i.model_dump() for i in body.items]
    )


@router.get("/drafts")
async def list_drafts(
    status: str | None = Query(None, max_length=30),
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(50, ge=1, le=100),
    user: User = Depends(
        require_permission("content.draft.read_all_masked")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.list_drafts(
        user, status=status, offset=offset, limit=limit
    )


@router.get("/drafts/{draft_id}")
async def get_draft(
    draft_id: UUID,
    user: User = Depends(
        require_permission("content.draft.read_all_masked")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.get_draft(user, draft_id)


@router.patch("/drafts/{draft_id}")
async def update_draft(
    draft_id: UUID,
    body: DraftPatchIn,
    user: User = Depends(
        require_permission("content.draft.edit_own")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.update_draft(
        user, draft_id, body.title,
        [i.model_dump() for i in body.items],
    )


@router.post("/drafts/{draft_id}/submit")
async def submit_draft(
    draft_id: UUID,
    user: User = Depends(
        require_permission("content.draft.submit_own")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.submit_draft(user, draft_id)


@router.post("/drafts/{draft_id}/withdraw")
async def withdraw_draft(
    draft_id: UUID,
    user: User = Depends(
        require_permission("content.draft.cancel_own")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.withdraw_draft(user, draft_id)


@router.post("/drafts/{draft_id}/cancel")
async def cancel_draft(
    draft_id: UUID,
    user: User = Depends(
        require_permission("content.draft.cancel_own")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.cancel_draft(user, draft_id)


async def _review(action: str, draft_id, item_id, body, request,
                  admin, session, catalog, words):
    if action == "approve":
        item = await session.scalar(
            select(ContentDraftItem).where(
                ContentDraftItem.id == item_id,
                ContentDraftItem.draft_id == draft_id,
            )
        )
        if item is None:
            raise NotFoundError("Không có mục nháp này.")
        if is_sensitive(item.content_type, item.operation, item.payload):
            await ManagerSecurityService(session).current_session(
                admin, request.cookies.get(MANAGEMENT_COOKIE),
                sensitive=True,
            )
    service = _manager_service(session, catalog, words)
    result = await service.review_item(
        admin, draft_id, item_id, action, body.reason
    )
    await catalog.sync_cache_after_write()
    return result


@router.post("/drafts/{draft_id}/items/{item_id}/approve")
async def approve_item(
    draft_id: UUID, item_id: UUID, body: ReviewIn, request: Request,
    admin: User = Depends(
        require_permission("content.draft.approve")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    return await _review("approve", draft_id, item_id, body, request,
                         admin, session, catalog, words)


@router.post("/drafts/{draft_id}/items/{item_id}/reject")
async def reject_item(
    draft_id: UUID, item_id: UUID, body: ReviewIn, request: Request,
    admin: User = Depends(
        require_permission("content.draft.reject")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    return await _review("reject", draft_id, item_id, body, request,
                         admin, session, catalog, words)


@router.post("/drafts/{draft_id}/items/{item_id}/request-changes")
async def request_changes_item(
    draft_id: UUID, item_id: UUID, body: ReviewIn, request: Request,
    admin: User = Depends(
        require_permission("content.draft.review")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    return await _review("request_changes", draft_id, item_id, body,
                         request, admin, session, catalog, words)


# -- Admin sửa thẳng ----------------------------------------------------------

async def _direct(content_type, operation, target_id, body, request,
                  admin, session, catalog, words):
    if is_sensitive(content_type, operation, body.payload):
        await ManagerSecurityService(session).current_session(
            admin, request.cookies.get(MANAGEMENT_COOKIE),
            sensitive=True,
        )
    service = _manager_service(session, catalog, words)
    result = await service.direct_write(
        admin, content_type, operation, target_id, body.payload,
        body.reason,
    )
    await catalog.sync_cache_after_write()
    return result


@router.post("/direct/{content_type}", status_code=201)
async def direct_create(
    content_type: Annotated[str, Path(max_length=20)], body: DirectIn, request: Request,
    admin: User = Depends(require_permission("admin.content")),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    return await _direct(content_type, "create", None, body, request,
                         admin, session, catalog, words)


@router.patch("/direct/{content_type}/{target_id}")
async def direct_update(
    content_type: Annotated[str, Path(max_length=20)], target_id: Annotated[str, Path(max_length=64)], body: DirectIn,
    request: Request,
    admin: User = Depends(require_permission("admin.content")),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    return await _direct(content_type, "update", target_id, body,
                         request, admin, session, catalog, words)


@router.post("/direct/{content_type}/{target_id}/soft-delete")
async def direct_soft_delete(
    content_type: Annotated[str, Path(max_length=20)], target_id: Annotated[str, Path(max_length=64)], body: DirectIn,
    request: Request,
    admin: User = Depends(require_permission("admin.content")),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    return await _direct(content_type, "soft_delete", target_id, body,
                         request, admin, session, catalog, words)


@router.post("/direct/{content_type}/{target_id}/restore")
async def direct_restore(
    content_type: Annotated[str, Path(max_length=20)], target_id: Annotated[str, Path(max_length=64)], body: DirectIn,
    request: Request,
    admin: User = Depends(require_permission("admin.content")),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    return await _direct(content_type, "restore", target_id, body,
                         request, admin, session, catalog, words)


# -- góp ý ---------------------------------------------------------------------

@router.get("/feedback")
async def list_feedback(
    status: str | None = Query(None, max_length=20),
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(50, ge=1, le=100),
    user: User = Depends(require_permission("feedback.read_masked")),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.list_feedback(
        user, status=status, offset=offset, limit=limit
    )


@router.get("/feedback/{feedback_id}")
async def get_feedback(
    feedback_id: UUID,
    user: User = Depends(require_permission("feedback.read_masked")),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.get_feedback(user, feedback_id)


@router.post("/feedback/{feedback_id}/reply")
async def reply_feedback(
    feedback_id: UUID, body: ReplyIn,
    user: User = Depends(require_permission("feedback.reply")),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.reply_feedback(user, feedback_id, body.reply)


@router.patch("/feedback/{feedback_id}/status")
async def feedback_status(
    feedback_id: UUID, body: FeedbackStatusIn,
    user: User = Depends(
        require_permission("feedback.status.update")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.update_feedback_status(
        user, feedback_id, body.status, body.reason
    )


@router.post("/feedback/{feedback_id}/withdraw-reply")
async def withdraw_reply(
    feedback_id: UUID, body: ReasonIn,
    user: User = Depends(
        require_permission("feedback.reply", sensitive=True)
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.withdraw_reply(
        user, feedback_id, body.reason
    )


# -- cấp/thu hồi Manager --------------------------------------------------------

@router.post("/roles/{user_id}/grant-manager")
async def grant_manager(
    user_id: UUID, body: RoleChangeIn,
    admin: User = Depends(
        require_permission("role.manager.grant", sensitive=True)
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.change_manager_role(
        admin, user_id, grant=True, reason=body.reason,
        confirm=body.confirm,
        expected_role_version=body.expected_role_version,
    )


@router.post("/roles/{user_id}/revoke-manager")
async def revoke_manager(
    user_id: UUID, body: RoleChangeIn,
    admin: User = Depends(
        require_permission("role.manager.revoke", sensitive=True)
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.change_manager_role(
        admin, user_id, grant=False, reason=body.reason,
        confirm=body.confirm,
        expected_role_version=body.expected_role_version,
    )


# -- thông báo ------------------------------------------------------------------

@router.get("/notifications")
async def list_notifications(
    user: User = Depends(
        require_permission("content.draft.read_all_masked")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.list_notifications(user)


@router.post("/notifications/{notification_id}/read")
async def read_notification(
    notification_id: UUID,
    user: User = Depends(
        require_permission("content.draft.read_all_masked")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _manager_service(session, catalog, words)
    return await service.mark_notification_read(user, notification_id)
