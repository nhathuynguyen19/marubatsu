"""Alias cấp/thu hồi Manager theo contract UI #877."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import User
from app.services.errors import ValidationError
from .deps import (
    get_catalog_service,
    get_word_service,
    require_permission,
)
from .manager_alias import ManagerRoleIn, _service

router = APIRouter(prefix="/auth", tags=["manager-alias"])


@router.post("/admin/users/{user_id}/manager-role")
async def admin_manager_role(
    user_id: UUID,
    body: ManagerRoleIn,
    admin: User = Depends(
        require_permission("role.manager.grant", sensitive=True)
    ),
    session: AsyncSession = Depends(get_session),
    catalog=Depends(get_catalog_service),
    words=Depends(get_word_service),
):
    if body.action not in ("grant", "revoke"):
        raise ValidationError("action phải là grant hoặc revoke.")
    service = _service(session, catalog, words)
    return await service.change_manager_role(
        admin, user_id, grant=body.action == "grant",
        reason=body.reason, confirm=True,
        expected_role_version=None,
    )
