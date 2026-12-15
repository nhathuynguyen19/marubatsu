"""Alias /admin/* theo contract UI Manager đã merge dev (#877).

UI Giám đốc Thiết kế - Kiệt gọi /admin/session, /admin/step-up,
/admin/drafts... Backend giữ API chính /manager/* và alias này
dịch sang cùng service, không sửa khu vực UI.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import User
from app.services.errors import StepUpRequiredError, ValidationError
from app.services.manager import ManagerService
from app.services.manager_content import ManagerContentService
from app.services.manager_security import (
    MANAGEMENT_COOKIE,
    SENSITIVE_STEP_UP_MINUTES,
    TRUSTED_COOKIE,
    ManagerSecurityService,
)
from .deps import (
    get_catalog_service,
    get_current_user_fresh,
    get_word_service,
    require_permission,
)
from .manager import _review, _set_cookies

router = APIRouter(prefix="/admin", tags=["manager-alias"])


class StepUpIn(BaseModel):
    code: str = Field(max_length=32)
    remember_device: bool = False
    sensitive: bool = False
    device_label: str | None = Field(default=None, max_length=100)


class CodeIn(BaseModel):
    code: str = Field(max_length=32)


class DraftsIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    items: list[dict] = Field(max_length=50)


class CommentIn(BaseModel):
    comment: str | None = Field(default=None, max_length=2000)
    reason: str | None = Field(default=None, max_length=2000)


class ManagerRoleIn(BaseModel):
    action: str = Field(max_length=20)
    reason: str = Field(max_length=500)


def _service(session, catalog, words) -> ManagerService:
    return ManagerService(
        session,
        content=ManagerContentService(
            session, words=words, catalog=catalog
        ),
    )


def _session_shape(user: User, status: dict, row=None) -> dict:
    sensitive_fresh = False
    if row is not None and row.last_step_up_at is not None:
        last = row.last_step_up_at
        if last.tzinfo is None:
            last = last.replace(tzinfo=timezone.utc)
        sensitive_fresh = last + timedelta(
            minutes=SENSITIVE_STEP_UP_MINUTES
        ) > datetime.now(timezone.utc)
    return {
        "role": user.role,
        "totp_enrolled": status["totp_enabled"],
        "step_up_required": row is None,
        "sensitive_fresh": sensitive_fresh,
        "recovery_codes_remaining": status[
            "recovery_codes_remaining"
        ],
    }


def _draft_shape(data: dict, viewer_id=None) -> dict:
    out = dict(data)
    out["owner_name"] = data.get("owner_display_name")
    # UI so owner_id với user hiện tại; không lộ id chủ nháp khác.
    out["owner_id"] = (
        str(viewer_id) if data.get("is_owner") and viewer_id
        else "other-manager"
    )
    items = []
    for item in data.get("items", []):
        shaped = dict(item)
        shaped["action"] = item["operation"]
        shaped["before"] = item.get("base_snapshot") or {}
        shaped["impact"] = "; ".join(item.get("warnings") or [])
        items.append(shaped)
    out["items"] = items
    return out


def _normalize_items(items: list[dict]) -> list[dict]:
    out = []
    for raw in items:
        payload = dict(raw.get("payload") or {})
        content_type = raw.get("content_type")
        # UI ngữ pháp gửi meaning; API chính dùng usage/meaning_vi.
        if content_type == "grammar" and "meaning" in payload:
            meaning = payload.pop("meaning")
            payload.setdefault("usage", meaning)
            payload.setdefault("meaning_vi", meaning)
            payload.setdefault("examples", [])
        target = raw.get("target_id")
        out.append({
            "content_type": content_type,
            "operation": raw.get("operation") or raw.get("action"),
            "target_id": str(target) if target not in (None, "") else None,
            "payload": payload,
            "depends_on_item_index": raw.get(
                "depends_on_item_index"
            ),
        })
    return out


@router.get("/session")
async def admin_session(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user_fresh),
    session: AsyncSession = Depends(get_session),
):
    security = ManagerSecurityService(session)
    status = await security.status(user)
    row = None
    try:
        row = await security.current_session(
            user, request.cookies.get(MANAGEMENT_COOKIE)
        )
    except StepUpRequiredError:
        # Máy tin cậy tự mở phiên thường khi vào tab quản lý.
        trusted = request.cookies.get(TRUSTED_COOKIE)
        if trusted and status["totp_enabled"]:
            try:
                result = await security.open_via_trusted(user, trusted)
                _set_cookies(response, request, result)
                row = result["session"]
            except StepUpRequiredError:
                row = None
    return _session_shape(user, status, row)


@router.post("/step-up")
async def admin_step_up(
    body: StepUpIn,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user_fresh),
    session: AsyncSession = Depends(get_session),
):
    security = ManagerSecurityService(session)
    if body.sensitive and request.cookies.get(MANAGEMENT_COOKIE):
        row = await security.confirm_sensitive(
            user, request.cookies.get(MANAGEMENT_COOKIE), body.code
        )
    else:
        result = await security.step_up(
            user, body.code,
            remember_device=body.remember_device,
            device_label=body.device_label,
        )
        _set_cookies(response, request, result)
        row = result["session"]
    return _session_shape(user, await security.status(user), row)


@router.post("/step-up/recovery")
async def admin_step_up_recovery(
    body: CodeIn,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user_fresh),
    session: AsyncSession = Depends(get_session),
):
    security = ManagerSecurityService(session)
    result = await security.step_up(user, body.code)
    _set_cookies(response, request, result)
    return _session_shape(
        user, await security.status(user), result["session"]
    )


@router.post("/totp/enroll")
async def admin_totp_enroll(
    user: User = Depends(get_current_user_fresh),
    session: AsyncSession = Depends(get_session),
):
    result = await ManagerSecurityService(session).enroll_start(user)
    return {
        "secret_manual": result["secret"],
        "otpauth_url": result["otpauth_url"],
    }


@router.post("/totp/confirm")
async def admin_totp_confirm(
    body: CodeIn,
    user: User = Depends(get_current_user_fresh),
    session: AsyncSession = Depends(get_session),
):
    security = ManagerSecurityService(session)
    result = await security.enroll_confirm(user, body.code)
    result["session"] = _session_shape(
        user, await security.status(user), None
    )
    return result


@router.get("/trusted-devices")
async def admin_trusted_devices(
    user: User = Depends(
        require_permission("content.draft.read_all_masked")
    ),
    session: AsyncSession = Depends(get_session),
):
    rows = await ManagerSecurityService(session).list_trusted_devices(
        user
    )
    return {"items": rows}


@router.delete("/trusted-devices/{device_id}")
async def admin_revoke_trusted_device(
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
async def admin_revoke_all_trusted_devices(
    user: User = Depends(
        require_permission("content.draft.read_all_masked")
    ),
    session: AsyncSession = Depends(get_session),
):
    await ManagerSecurityService(session).revoke_all_trusted_devices(
        user
    )
    return {"ok": True}


@router.get("/drafts")
async def admin_list_drafts(
    scope: str | None = Query(None, max_length=20),
    user: User = Depends(
        require_permission("content.draft.read_all_masked")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _service(session, catalog, words)
    data = await service.list_drafts(user, limit=100)
    drafts = []
    for summary in data["drafts"]:
        full = await service.get_draft(
            user, UUID(summary["id"]), audit_read=False
        )
        drafts.append(_draft_shape(full, user.id))
    return {"items": drafts}


@router.post("/drafts", status_code=201)
async def admin_create_draft(
    body: DraftsIn,
    user: User = Depends(
        require_permission("content.draft.edit_own")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _service(session, catalog, words)
    data = await service.create_draft(
        user, body.title or "Nháp Manager",
        _normalize_items(body.items),
    )
    return _draft_shape(data, user.id)


@router.patch("/drafts/{draft_id}")
async def admin_update_draft(
    draft_id: UUID,
    body: DraftsIn,
    user: User = Depends(
        require_permission("content.draft.edit_own")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _service(session, catalog, words)
    data = await service.update_draft(
        user, draft_id, body.title, _normalize_items(body.items)
    )
    return _draft_shape(data, user.id)


@router.post("/drafts/{draft_id}/submit")
async def admin_submit_draft(
    draft_id: UUID,
    user: User = Depends(
        require_permission("content.draft.submit_own")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _service(session, catalog, words)
    return _draft_shape(await service.submit_draft(user, draft_id), user.id)


@router.post("/drafts/{draft_id}/withdraw")
async def admin_withdraw_draft(
    draft_id: UUID,
    user: User = Depends(
        require_permission("content.draft.cancel_own")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _service(session, catalog, words)
    return _draft_shape(await service.withdraw_draft(user, draft_id), user.id)


@router.get("/review-queue")
async def admin_review_queue(
    admin: User = Depends(
        require_permission("content.draft.review")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    service = _service(session, catalog, words)
    data = await service.list_drafts(
        admin, status="pending_review", limit=100
    )
    drafts = []
    for summary in data["drafts"]:
        full = await service.get_draft(
            admin, UUID(summary["id"]), audit_read=False
        )
        drafts.append(_draft_shape(full, admin.id))
    return {"items": drafts}


async def _alias_review(action, draft_id, item_id, body, request,
                        admin, session, catalog, words):
    from .manager import ReviewIn
    result = await _review(
        action, draft_id, item_id,
        ReviewIn(reason=body.comment or body.reason),
        request, admin, session, catalog, words,
    )
    return _draft_shape(result, admin.id)


@router.post("/drafts/{draft_id}/items/{item_id}/approve")
async def admin_approve_item(
    draft_id: UUID, item_id: UUID, body: CommentIn,
    request: Request,
    admin: User = Depends(
        require_permission("content.draft.approve")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    return await _alias_review(
        "approve", draft_id, item_id, body, request, admin,
        session, catalog, words,
    )


@router.post("/drafts/{draft_id}/items/{item_id}/reject")
async def admin_reject_item(
    draft_id: UUID, item_id: UUID, body: CommentIn,
    request: Request,
    admin: User = Depends(
        require_permission("content.draft.reject")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    return await _alias_review(
        "reject", draft_id, item_id, body, request, admin,
        session, catalog, words,
    )


@router.post("/drafts/{draft_id}/items/{item_id}/request-changes")
async def admin_request_changes_item(
    draft_id: UUID, item_id: UUID, body: CommentIn,
    request: Request,
    admin: User = Depends(
        require_permission("content.draft.review")
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    return await _alias_review(
        "request_changes", draft_id, item_id, body, request, admin,
        session, catalog, words,
    )
