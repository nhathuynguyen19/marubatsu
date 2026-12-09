"""Router Auth — đăng ký / xác minh / đăng nhập / JWT / quên mật khẩu /
quản trị user — Marubatsu (Phần 3 §7).

- Đăng ký: luôn báo "đã gửi link xác minh" như nhau dù email đã tồn
  tại (§7.2 — không tiết lộ qua giao diện).
- Đăng nhập bị chặn tới khi xác minh email (Đ6); sai 5 lần liên tiếp
  khóa 15 phút (Đ14).
- Verify-email là GET vì link trong email bấm trực tiếp (DevMailer
  dựng URL dạng /auth/verify-email?token=...).
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Response

from app.models import User
from app.schemas import (
    ChangePasswordIn,
    ForgotPasswordIn,
    LoginIn,
    MessageOut,
    RefreshIn,
    RegisterIn,
    ResendVerificationIn,
    ResetPasswordIn,
    SetActivatedIn,
    SetRoleIn,
    TokenOut,
    UserOut,
)
from app.services.auth import AccessClaims, AuthService, LoginResult
from .deps import get_auth_service, get_current_user, require_admin

router = APIRouter(prefix="/auth", tags=["auth"])


def _token_out(result: LoginResult) -> TokenOut:
    return TokenOut(
        access_token=result.access_token,
        refresh_token=result.refresh_token,
        access_expires_at=result.access_expires_at,
        refresh_expires_at=result.refresh_expires_at,
        user_id=result.user_id,
        roles=result.roles,
    )


@router.post("/register", status_code=201, response_model=MessageOut)
async def register(
    body: RegisterIn, auth: AuthService = Depends(get_auth_service)
):
    result = await auth.register(
        email=body.email, password=body.password, name=body.name
    )
    return MessageOut(
        message=(
            "Đã gửi link xác minh tới email. "
            "Kiểm tra hộp thư để kích hoạt tài khoản."
        )
    )


@router.get("/verify-email", response_model=MessageOut)
async def verify_email(
    token: str, auth: AuthService = Depends(get_auth_service)
):
    user = await auth.verify_email(token=token)
    return MessageOut(
        message=f"Đã xác minh email {user.email} — đăng nhập được rồi."
    )


@router.post("/resend-verification", response_model=MessageOut)
async def resend_verification(
    body: ResendVerificationIn,
    auth: AuthService = Depends(get_auth_service),
):
    await auth.resend_verification(email=body.email)
    return MessageOut(
        message=(
            "Nếu email chưa xác minh thì link mới đã được gửi — "
            "kiểm tra hộp thư."
        )
    )


@router.post("/login", response_model=TokenOut)
async def login(
    body: LoginIn, auth: AuthService = Depends(get_auth_service)
):
    result = await auth.login(
        email=body.email,
        password=body.password,
        device_label=body.device_label,
    )
    return _token_out(result)


@router.post("/refresh", response_model=TokenOut)
async def refresh(
    body: RefreshIn, auth: AuthService = Depends(get_auth_service)
):
    result = await auth.refresh(refresh_token=body.refresh_token)
    return _token_out(result)


@router.post("/logout", status_code=204)
async def logout(
    body: RefreshIn, auth: AuthService = Depends(get_auth_service)
):
    await auth.logout(refresh_token=body.refresh_token)
    return Response(status_code=204)


@router.post("/logout-everywhere", response_model=dict)
async def logout_everywhere(
    user: User = Depends(get_current_user),
    auth: AuthService = Depends(get_auth_service),
):
    revoked = await auth.logout_everywhere(user_id=user.id)
    return {"revoked": revoked}


@router.post("/forgot-password", response_model=MessageOut)
async def forgot_password(
    body: ForgotPasswordIn,
    auth: AuthService = Depends(get_auth_service),
):
    await auth.request_password_reset(email=body.email)
    return MessageOut(
        message=(
            "Nếu email có tài khoản thì link đặt lại mật khẩu đã "
            "được gửi — kiểm tra hộp thư."
        )
    )


@router.post("/reset-password", response_model=MessageOut)
async def reset_password(
    body: ResetPasswordIn,
    auth: AuthService = Depends(get_auth_service),
):
    await auth.reset_password(
        token=body.token, new_password=body.new_password
    )
    return MessageOut(message="Đã đặt lại mật khẩu — đăng nhập lại.")


@router.post("/change-password", response_model=MessageOut)
async def change_password(
    body: ChangePasswordIn,
    user: User = Depends(get_current_user),
    auth: AuthService = Depends(get_auth_service),
):
    await auth.change_password(
        user_id=user.id,
        current_password=body.current_password,
        new_password=body.new_password,
    )
    return MessageOut(message="Đã đổi mật khẩu.")


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return user


# -- Quản trị user (Đ15) ---------------------------------------------------


@router.get("/admin/users", response_model=list[UserOut])
async def list_users(
    offset: int = 0,
    limit: int = 100,
    claims: AccessClaims = Depends(require_admin),
    auth: AuthService = Depends(get_auth_service),
):
    return await auth.list_users(
        admin_id=claims.user_id, offset=offset, limit=limit
    )


@router.patch("/admin/users/{user_id}/role", response_model=UserOut)
async def set_user_role(
    user_id: UUID,
    body: SetRoleIn,
    claims: AccessClaims = Depends(require_admin),
    auth: AuthService = Depends(get_auth_service),
):
    return await auth.set_user_role(
        admin_id=claims.user_id, user_id=user_id, role=body.role
    )


@router.patch("/admin/users/{user_id}/activated", response_model=UserOut)
async def set_user_activated(
    user_id: UUID,
    body: SetActivatedIn,
    claims: AccessClaims = Depends(require_admin),
    auth: AuthService = Depends(get_auth_service),
):
    return await auth.set_user_activated(
        admin_id=claims.user_id,
        user_id=user_id,
        is_activated=body.is_activated,
    )
