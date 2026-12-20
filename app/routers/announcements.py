"""Router chuông thông báo: public/read + quản trị Manager/Admin."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import JSONResponse, Response

from app.db import get_session
from app.http_etag import if_none_match_matches
from app.models.users import User
from app.rate_limit import limiter
from app.routers.deps import (
    get_current_user, get_optional_user_id, require_permission,
)
from app.services.announcements import AnnouncementService
from app.services.errors import AuthenticationError

router = APIRouter(tags=["announcements"])


class AnnouncementIn(BaseModel):
    category: str
    title: str
    summary: str | None = None
    body: str
    version_label: str | None = None
    cta_path: str | None = None
    publish_now: bool = False
    deploy_ref: str | None = None


class AnnouncementPatchIn(BaseModel):
    category: str | None = None
    title: str | None = None
    summary: str | None = None
    body: str | None = None
    version_label: str | None = None
    cta_path: str | None = None
    revision: int | None = None
    mark_unread_again: bool = False


class ReasonIn(BaseModel):
    reason: str | None = None


class MergeReadsIn(BaseModel):
    ids: list[str] = Field(default_factory=list, max_length=200)


def _svc(session: AsyncSession = Depends(get_session)):
    return AnnouncementService(session)


def _ip(request: Request) -> str | None:
    return request.client.host if request.client else None


def _db_unavailable() -> JSONResponse:
    """DB unavailable on a public read: 503 envelope, not 500.

    President decision 20/12/2026 (A114): guests are blocked from
    announcements endpoints (guest bell removed); authenticated
    DB failure degrades to 503, frontend keeps the last badge.
    """
    return JSONResponse(
        status_code=503,
        content={"code": "service_error",
                 "message": "Đã xảy ra lỗi — thử lại sau."},
    )


def _require_user_id(user_id):
    if user_id is None:
        raise AuthenticationError("Chưa đăng nhập.")
    return user_id


def _etag_response(request: Request, payload: dict):
    etag = payload.pop("etag", None)
    headers = {"Cache-Control": "private, max-age=0, must-revalidate"}
    if etag:
        headers["ETag"] = etag
        if if_none_match_matches(
                request.headers.get("if-none-match"), etag):
            return Response(status_code=304, headers=headers)
    return JSONResponse(payload, headers=headers)


@router.get("/announcements")
@limiter.limit("60/minute")
async def list_announcements(
        request: Request, limit: int = Query(20, ge=1, le=50),
        cursor: str | None = Query(None, max_length=200),
        user_id=Depends(get_optional_user_id),
        svc: AnnouncementService = Depends(_svc)):
    _require_user_id(user_id)
    try:
        payload = await svc.list_public(
            user_id=user_id, limit=limit, cursor=cursor)
    except (SQLAlchemyError, OSError):
        return _db_unavailable()
    return _etag_response(request, payload)


@router.get("/announcements/unread-count")
@limiter.limit("60/minute")
async def unread_count(
        request: Request,
        user_id=Depends(get_optional_user_id),
        svc: AnnouncementService = Depends(_svc)):
    _require_user_id(user_id)
    try:
        payload = await svc.unread(user_id=user_id)
        payload["etag"] = await svc.etag(user_id=user_id)
    except (SQLAlchemyError, OSError):
        return _db_unavailable()
    return _etag_response(request, payload)


@router.post("/announcements/read-all")
async def read_all(user: User = Depends(get_current_user),
                   svc: AnnouncementService = Depends(_svc)):
    return await svc.read_all(user_id=user.id)


@router.post("/announcements/merge-reads")
async def merge_reads(body: MergeReadsIn,
                      user: User = Depends(get_current_user),
                      svc: AnnouncementService = Depends(_svc)):
    return await svc.merge_reads(user_id=user.id, ids=body.ids)


@router.post("/announcements/{announcement_id}/read")
async def mark_read(announcement_id: uuid.UUID,
                    user: User = Depends(get_current_user),
                    svc: AnnouncementService = Depends(_svc)):
    return await svc.mark_read(
        user_id=user.id, announcement_id=announcement_id)


# -- Quản trị: phiên quản lý 2FA qua require_permission -------------

@router.get("/admin/announcements")
async def admin_list(
        status: str | None = Query(None, max_length=20),
        source: str | None = Query(None, max_length=20),
        limit: int = Query(50, ge=1, le=50),
        cursor: str | None = Query(None, max_length=200),
        actor: User = Depends(
            require_permission("announcement.draft.preview")),
        svc: AnnouncementService = Depends(_svc)):
    return await svc.list_admin(
        actor=actor, status=status, source=source,
        limit=limit, cursor=cursor)


@router.post("/admin/announcements", status_code=201)
async def admin_create(
        body: AnnouncementIn, request: Request,
        actor: User = Depends(
            require_permission("announcement.draft.create")),
        svc: AnnouncementService = Depends(_svc)):
    return await svc.create(
        actor=actor, data=body.model_dump(),
        publish_now=body.publish_now, ip=_ip(request))


@router.post("/admin/announcements/deploy-draft")
async def admin_deploy_draft(
        body: AnnouncementIn, request: Request,
        actor: User = Depends(require_permission(
            "announcement.deploy_draft.review", sensitive=True)),
        svc: AnnouncementService = Depends(_svc)):
    return await svc.create_deploy_draft(
        actor=actor, data=body.model_dump(), ip=_ip(request))


@router.get("/admin/announcements/{announcement_id}/preview")
async def admin_preview(
        announcement_id: uuid.UUID,
        actor: User = Depends(
            require_permission("announcement.draft.preview")),
        svc: AnnouncementService = Depends(_svc)):
    return await svc.preview(
        actor=actor, announcement_id=announcement_id)


@router.patch("/admin/announcements/{announcement_id}")
async def admin_update(
        announcement_id: uuid.UUID, body: AnnouncementPatchIn,
        request: Request,
        actor: User = Depends(
            require_permission("announcement.draft.edit_own")),
        svc: AnnouncementService = Depends(_svc)):
    return await svc.update(
        actor=actor, announcement_id=announcement_id,
        data=body.model_dump(exclude_unset=True), ip=_ip(request))


@router.post("/admin/announcements/{announcement_id}/submit")
async def admin_submit(
        announcement_id: uuid.UUID, request: Request,
        actor: User = Depends(
            require_permission("announcement.draft.edit_own")),
        svc: AnnouncementService = Depends(_svc)):
    return await svc.submit(
        actor=actor, announcement_id=announcement_id, ip=_ip(request))


@router.post("/admin/announcements/{announcement_id}/publish")
async def admin_publish(
        announcement_id: uuid.UUID, body: ReasonIn, request: Request,
        actor: User = Depends(require_permission(
            "announcement.publish", sensitive=True)),
        svc: AnnouncementService = Depends(_svc)):
    return await svc.transition(
        actor=actor, announcement_id=announcement_id,
        action="publish", reason=body.reason, ip=_ip(request))


@router.post("/admin/announcements/{announcement_id}/hide")
async def admin_hide(
        announcement_id: uuid.UUID, body: ReasonIn, request: Request,
        actor: User = Depends(require_permission(
            "announcement.hide", sensitive=True)),
        svc: AnnouncementService = Depends(_svc)):
    return await svc.transition(
        actor=actor, announcement_id=announcement_id,
        action="hide", reason=body.reason, ip=_ip(request))


@router.post("/admin/announcements/{announcement_id}/restore")
async def admin_restore(
        announcement_id: uuid.UUID, body: ReasonIn, request: Request,
        actor: User = Depends(require_permission(
            "announcement.restore", sensitive=True)),
        svc: AnnouncementService = Depends(_svc)):
    return await svc.transition(
        actor=actor, announcement_id=announcement_id,
        action="restore", reason=body.reason, ip=_ip(request))


@router.post("/admin/announcements/{announcement_id}/discard")
async def admin_discard(
        announcement_id: uuid.UUID, body: ReasonIn, request: Request,
        actor: User = Depends(require_permission(
            "announcement.discard", sensitive=True)),
        svc: AnnouncementService = Depends(_svc)):
    return await svc.transition(
        actor=actor, announcement_id=announcement_id,
        action="discard", reason=body.reason, ip=_ip(request))
