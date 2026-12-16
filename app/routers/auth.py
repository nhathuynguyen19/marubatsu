"""Router Auth — đăng ký / đăng nhập / JWT / quên mật khẩu /
quản trị user — Marubatsu (Phần 3 §7).

- Đăng ký: email đã tồn tại → 422 "Email đã được sử dụng."
  (mã email_taken; anh chốt 2026-12-10 — đổi so với §7.2 cũ là
  giấu). Vẫn gửi email nhắc cho chủ email trước khi trả lỗi.
  Xác minh email trở lại
  (Đ6 đảo lại 2026-12-10): đăng ký xong gửi email xác minh, bấm
  link GET /auth/verify-email thì kích hoạt; đăng nhập CHẶN khi
  chưa xác minh (anh chốt 2026-12-10 16:53: xác minh CHỈ CHẶN
  ĐĂNG NHẬP, không chặn dùng app).
- Sai 5 lần liên tiếp khóa 15 phút (Đ14).
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request, Response

from app.avatar_r2 import (
    avatar_key,
    delete_user_avatar_objects,
    detect_avatar,
    r2_put,
)
from app.captcha import AltchaCaptcha
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_session
from app.services.audit import record_audit
from app.models import User
from app.rate_limit import (
    AVATAR_LIMIT,
    DELETE_ACCOUNT_LIMIT,
    FORGOT_PASSWORD_LIMIT,
    LOGIN_LIMIT,
    REGISTER_LIMIT,
    RESET_PASSWORD_LIMIT,
    RESEND_VERIFICATION_LIMIT,
    _sync_user_key,
    limiter,
)
from app.schemas import (
    ChangeDisplayNameIn,
    ChangePasswordIn,
    ChangeUsernameIn,
    CreateUserIn,
    DeleteAccountIn,
    ForgotPasswordIn,
    LoginIn,
    MessageOut,
    RefreshIn,
    RankingPublicIn,
    RegisterIn,
    ResendVerificationIn,
    ResetPasswordIn,
    SetActivatedIn,
    SetRoleIn,
    TokenOut,
    UserOut,
)
from app.services.auth import AccessClaims, AuthService, LoginResult
from app.services.ranking_cache import invalidate_ranking_cache
from app.services.errors import ValidationError
from app.services.study_state import StudyStateService
from .deps import (
    get_auth_service,
    get_captcha_verifier,
    get_current_user,
    get_study_state_service,
    record_last_login_background,
    require_admin,
)

router = APIRouter(prefix="/auth", tags=["auth"])

_avatar_guards: dict[UUID, asyncio.Lock] = {}


@asynccontextmanager
async def _avatar_guard(user_id: UUID):
    """Tuần tự hóa upload/xóa avatar (và xóa tài khoản dọn avatar)
    theo user trong tiến trình.

    Không có khóa này, hai upload song song cùng tính version từ
    avatar_url bản chụp cũ -> cùng key R2 ghi đè nhau; xóa chạy
    đua upload liệt kê prefix thấy object mới vừa put rồi xóa
    luôn trong khi DB sắp trỏ sang object đó (hoặc ngược lại DB
    bị ghi None đè lên upload vừa xong, object thành mồ côi).
    User khác nhau không chặn nhau; dọn khóa khi hết người chờ.
    """
    lock = _avatar_guards.get(user_id)
    if lock is None:
        lock = asyncio.Lock()
        _avatar_guards[user_id] = lock
    await lock.acquire()
    try:
        yield
    finally:
        lock.release()
        waiters = getattr(lock, "_waiters", None)
        if not lock.locked() and not waiters:
            if _avatar_guards.get(user_id) is lock:
                del _avatar_guards[user_id]


async def _fresh_avatar_url(user_id: UUID) -> str | None:
    """avatar_url hiện tại trong DB (bản chụp get_current_user có
    thể cũ khi lượt song song vừa commit trong lúc chờ khóa)."""
    from app.db import AsyncSessionLocal

    async with AsyncSessionLocal() as session:
        row = await session.get(User, user_id)
        return row.avatar_url if row is not None else None


def _token_out(result: LoginResult) -> TokenOut:
    return TokenOut(
        access_token=result.access_token,
        refresh_token=result.refresh_token,
        access_expires_at=result.access_expires_at,
        refresh_expires_at=result.refresh_expires_at,
        user_id=result.user_id,
        roles=result.roles,
        user=UserOut.model_validate(result.user),
        current_course_id=result.current_course_id,
        current_lesson_id=result.current_lesson_id,
    )


@router.get("/captcha-challenge")
async def captcha_challenge(
    verifier: AltchaCaptcha = Depends(get_captcha_verifier),
):
    """Thử thách CAPTCHA mới cho widget ALTCHA (không cần đăng nhập)."""
    return verifier.create_challenge()


@router.get("/captcha-challenge-v1")
async def captcha_challenge_v1(
    verifier: AltchaCaptcha = Depends(get_captcha_verifier),
):
    """Thử thách CAPTCHA v1 (SHA-256 thuần) cho trình duyệt không có
    secure context — widget ALTCHA không chạy được ở đó (xem
    app/captcha.py). Không cần đăng nhập."""
    return verifier.create_challenge_v1()


@router.post("/register", status_code=201, response_model=MessageOut)
@limiter.limit(REGISTER_LIMIT)
async def register(
    request: Request,
    body: RegisterIn,
    auth: AuthService = Depends(get_auth_service),
    verifier: AltchaCaptcha = Depends(get_captcha_verifier),
):
    if not verifier.verify(body.captcha):
        raise ValidationError(
            "Xác minh CAPTCHA không thành công — tải lại trang và thử lại."
        )
    result = await auth.register(
        username=body.username,
        email=body.email,
        password=body.password,
        name=body.name,
        consent=body.consent,
        policy_version=body.policy_version,
    )
    return MessageOut(
        message=(
            "Đăng ký xong — kiểm tra email để xác minh tài khoản "
            "(link có hiệu lực 24 giờ)."
        )
    )


@router.get("/verify-email", response_model=MessageOut)
async def verify_email(
    token: str = Query(..., min_length=1, max_length=512),
    auth: AuthService = Depends(get_auth_service),
):
    """Bấm link trong email xác minh → kích hoạt tài khoản."""
    await auth.verify_email(token=token)
    return MessageOut(message="Đã xác minh email — tài khoản đã kích hoạt.")


@router.post("/resend-verification", response_model=MessageOut)
@limiter.limit(RESEND_VERIFICATION_LIMIT)
async def resend_verification(
    request: Request,
    body: ResendVerificationIn,
    auth: AuthService = Depends(get_auth_service),
):
    await auth.resend_verification(email=body.email)
    return MessageOut(
        message=(
            "Nếu email chưa xác minh thì link xác minh mới đã "
            "được gửi — kiểm tra hộp thư."
        )
    )


@router.post("/login", response_model=TokenOut)
@limiter.limit(LOGIN_LIMIT)
async def login(
    request: Request,
    body: LoginIn,
    background_tasks: BackgroundTasks,
    auth: AuthService = Depends(get_auth_service),
    verifier: AltchaCaptcha = Depends(get_captcha_verifier),
):
    if not verifier.verify(body.captcha):
        raise ValidationError(
            "Xác minh CAPTCHA không thành công — tải lại trang và thử lại."
        )
    result = await auth.login(
        email=body.email,
        password=body.password,
        device_label=body.device_label,
    )
    if result.login_at is not None:
        background_tasks.add_task(
            record_last_login_background,
            result.user_id,
            result.login_at,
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
@limiter.limit(FORGOT_PASSWORD_LIMIT)
async def forgot_password(
    request: Request,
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
@limiter.limit(RESET_PASSWORD_LIMIT)
async def reset_password(
    request: Request,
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
async def me(
    user: User = Depends(get_current_user),
    states: StudyStateService = Depends(get_study_state_service),
):
    # Denormalized khóa/bài đang học để máy mới hiện đúng bài
    # trước khi tải full (V15).
    state = await states.get_state(user.id, "study")
    out = UserOut.model_validate(user)
    if state is not None:
        out.current_course_id = state.current_course_id
        out.current_lesson_id = state.current_lesson_id
        out.sidebar_is_collapsed = bool(state.sidebar_is_collapsed)
    return out


@router.patch("/me/display-name", response_model=UserOut)
async def change_display_name(
    body: ChangeDisplayNameIn,
    user: User = Depends(get_current_user),
    auth: AuthService = Depends(get_auth_service),
):
    """Doi ten hien thi (user.name): khong duy nhat/cooldown,
    toi da 100 ky tu, rong = xoa. Username giu nguyen."""
    updated = await auth.change_display_name(
        user_id=user.id, name=body.name
    )
    return UserOut.model_validate(updated)


@router.patch("/me/username", response_model=UserOut)
async def change_username(
    body: ChangeUsernameIn,
    user: User = Depends(get_current_user),
    auth: AuthService = Depends(get_auth_service),
):
    """Đổi username duy nhất, chữ thường, chặn đổi dưới 1 ngày."""
    updated = await auth.change_username(
        user_id=user.id, username=body.username
    )
    return UserOut.model_validate(updated)


@router.put("/me/avatar")
@router.post("/me/avatar")
@limiter.limit(AVATAR_LIMIT, key_func=_sync_user_key)
async def upload_avatar(
    request: Request,
    user: User = Depends(get_current_user),
):
    """Avatar WebP lên R2, xóa cũ, quota 9GB qua env."""
    if "multipart/form-data" in request.headers.get(
        "content-type", ""
    ):
        form = await request.form()
        upload = form.get("file")
        data = await upload.read() if upload is not None else b""
    else:
        data = await request.body()
    try:
        ext, content_type = detect_avatar(data)
    except ValueError as exc:
        from app.services.errors import ValidationError

        raise ValidationError(str(exc)) from exc
    if not (settings.r2_endpoint and settings.r2_bucket):
        from fastapi.responses import JSONResponse

        return JSONResponse(
            status_code=503,
            content={
                "code": "service_error",
                "message": "Kho avatar chưa cấu hình.",
            },
        )
    async with _avatar_guard(user.id):
        return await _upload_avatar_locked(user, data, ext, content_type)


async def _upload_avatar_locked(user, data, ext, content_type):
    try:
        import re

        current_url = await _fresh_avatar_url(user.id)
        match = re.search(r"/(\d+)\.(?:webp|png|jpg)$", current_url or "")
        version = int(match.group(1)) + 1 if match else 1
        key = avatar_key(user.id, version).rsplit(".", 1)[0] + f".{ext}"
        base = (settings.r2_public_url or settings.r2_public_base_url or "").strip()
        if not base:
            raise RuntimeError("missing public url")
        await r2_put(settings, key, data, content_type)
        url = f"{base.rstrip('/')}/{key}"
        from sqlalchemy import update

        from app.db import AsyncSessionLocal
        from app.services.auth import user_cache

        async with AsyncSessionLocal() as session:
            await session.execute(
                update(User)
                .where(User.id == user.id)
                .values(avatar_url=url)
            )
            await session.commit()
        user_cache.invalidate(user.id)
        # Đổi avatar: xóa object cũ thật trên R2 (DPIA 14/12) —
        # best-effort sau khi ảnh mới đã lên + DB đã trỏ sang ảnh
        # mới; lỗi chỉ ghi log, lần đổi/xóa sau liệt kê prefix sẽ
        # dọn nốt object sót.
        try:
            await delete_user_avatar_objects(
                settings, user.id, keep_key=key
            )
        except Exception as exc:
            import logging

            logging.getLogger("app.avatar").warning(
                "avatar_r2_old_delete_failed type=%s code=%s",
                type(exc).__name__,
                getattr(exc, "code", "unknown"),
            )
        return {"avatar_url": url, "key": key}
    except Exception as exc:
        import logging

        logging.getLogger("app.avatar").warning(
            "avatar_r2_failed type=%s code=%s r2_message=%s",
            type(exc).__name__,
            getattr(exc, "code", None)
            or (str(exc) if str(exc).startswith("r2_status_") else "unknown"),
            getattr(exc, "r2_message", "") or "-",
        )
        from fastapi.responses import JSONResponse

        return JSONResponse(
            status_code=503,
            content={
                "code": "service_error",
                "message": "Kho avatar đang bận, thử lại sau.",
            },
        )


@router.delete("/me/avatar")
@limiter.limit(AVATAR_LIMIT, key_func=_sync_user_key)
async def delete_avatar(
    request: Request, user: User = Depends(get_current_user)
):
    """Xóa avatar: xóa object thật trên R2 rồi gỡ avatar_url.

    Lỗi R2 -> 503 và giữ nguyên avatar_url để thử lại (không để
    ảnh còn truy cập được trên bucket công khai mà hồ sơ đã gỡ).
    """
    if not user.avatar_url:
        # Audit đợt 4: chưa có avatar thì no-op idempotent,
        # không gọi R2/DB mỗi lần spam/retry. Upload song song
        # chưa commit thì lượt xóa này xếp trước upload đó.
        return {"avatar_url": None}
    async with _avatar_guard(user.id):
        return await _delete_avatar_locked(user)


async def _delete_avatar_locked(user):
    current_url = await _fresh_avatar_url(user.id)
    if not current_url:
        # Audit đợt 4: chưa có avatar thì no-op idempotent,
        # không gọi R2 liệt kê/xóa mỗi lần spam/retry. Đọc tươi
        # trong khóa: lượt xóa song song thứ hai thấy None ở đây.
        return {"avatar_url": None}
    from sqlalchemy import update

    from app.db import AsyncSessionLocal
    from app.services.auth import user_cache

    try:
        await delete_user_avatar_objects(
            settings, user.id, avatar_url=current_url
        )
    except Exception as exc:
        import logging

        logging.getLogger("app.avatar").warning(
            "avatar_r2_delete_failed type=%s code=%s",
            type(exc).__name__,
            getattr(exc, "code", "unknown"),
        )
        from fastapi.responses import JSONResponse

        return JSONResponse(
            status_code=503,
            content={
                "code": "service_error",
                "message": "Kho avatar đang bận, thử lại sau.",
            },
        )
    async with AsyncSessionLocal() as session:
        await session.execute(
            update(User)
            .where(User.id == user.id)
            .values(avatar_url=None)
        )
        await session.commit()
    user_cache.invalidate(user.id)
    return {"avatar_url": None}


@router.patch("/me/tour-seen", response_model=UserOut)
async def set_tour_seen(
    body: dict,
    user: User = Depends(get_current_user),
    auth: AuthService = Depends(get_auth_service),
):
    """Khởi tạo false hiện tour, true đã xem, nút xem lại đặt false."""
    updated = await auth.set_tour_seen(
        user_id=user.id, tour_seen=bool(body.get("tour_seen", True))
    )
    return UserOut.model_validate(updated)


@router.patch("/me/ranking-public", response_model=UserOut)
async def set_ranking_public(
    body: RankingPublicIn,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    """Bật/tắt hiện công khai trên bảng xếp hạng (14/12).

    Ẩn chỉ gỡ tên/ảnh/điểm khỏi bảng + league công khai; tiến độ,
    điểm riêng và hạng tham chiếu của chính mình vẫn giữ. Cache
    ranking công khai invalidate ngay để lần tải kế tiếp đúng.
    Audit trigger V32 ghi thay đổi users cùng transaction.
    """
    # NULL = hiện công khai (chỉ False mới ẩn).
    if (user.ranking_public is not False) == bool(body.ranking_public):
        # Audit đợt 4: cùng giá trị là no-op — không ghi DB/audit,
        # không bust cache xếp hạng công khai mỗi lần spam/retry.
        return UserOut.model_validate(user)
    import sqlalchemy as sa

    await session.execute(
        sa.update(User)
        .where(User.id == user.id)
        .values(ranking_public=body.ranking_public)
    )
    await session.commit()
    user.ranking_public = body.ranking_public
    invalidate_ranking_cache()
    return UserOut.model_validate(user)


@router.delete("/me", status_code=204)
@limiter.limit(DELETE_ACCOUNT_LIMIT)
async def delete_own_account(
    request: Request,
    body: DeleteAccountIn,
    user: User = Depends(get_current_user),
    auth: AuthService = Depends(get_auth_service),
):
    """User tự xóa cứng tài khoản của chính mình (audit pháp lý, mục
    2): bắt buộc nhập mật khẩu hiện tại; thành công → 204, không
    body. Chỉ xóa được chính mình (không có user_id trên path)."""
    async def _avatar_cleanup(db_user) -> None:
        # Chạy trong service sau khi mật khẩu đã đúng: xóa mọi
        # object avatar trên R2; lỗi -> lỗi nghiệp vụ, tài khoản
        # còn nguyên để thử lại.
        try:
            await delete_user_avatar_objects(
                settings, db_user.id, avatar_url=db_user.avatar_url
            )
        except Exception as exc:
            import logging

            logging.getLogger("app.avatar").warning(
                "avatar_r2_account_delete_failed type=%s code=%s",
                type(exc).__name__,
                getattr(exc, "code", "unknown"),
            )
            from app.services.errors import ServiceError

            raise ServiceError(
                "Kho avatar đang bận, thử lại sau."
            ) from exc

    async with _avatar_guard(user.id):
        await auth.delete_own_account(
            user_id=user.id,
            password=body.password,
            avatar_cleanup=_avatar_cleanup,
        )
    return Response(status_code=204)


# -- Quản trị user (Đ15) ---------------------------------------------------


@router.get("/admin/users", response_model=list[UserOut])
async def list_users(
    offset: int = Query(0, ge=0, le=1000000),
    limit: int = Query(100, ge=1, le=2000),
    claims: AccessClaims = Depends(require_admin),
    auth: AuthService = Depends(get_auth_service),
):
    return await auth.list_users(
        admin_id=claims.user_id, offset=offset, limit=limit
    )


@router.post("/admin/users", response_model=UserOut, status_code=201)
async def create_user(
    body: CreateUserIn,
    claims: AccessClaims = Depends(require_admin),
    auth: AuthService = Depends(get_auth_service),
    session: AsyncSession = Depends(get_session),
):
    row = await auth.create_user_by_admin(
        admin_id=claims.user_id,
        email=body.email,
        password=body.password,
        name=body.name,
        username=body.username,
        role=body.role,
    )
    await record_audit(session, actor_id=claims.user_id, action='user.create', target_type='user', target_id=row.id, summary={'role': body.role})
    return row


@router.patch("/admin/users/{user_id}/role", response_model=UserOut)
async def set_user_role(
    user_id: UUID,
    body: SetRoleIn,
    claims: AccessClaims = Depends(require_admin),
    auth: AuthService = Depends(get_auth_service),
    session: AsyncSession = Depends(get_session),
):
    row = await auth.set_user_role(
        admin_id=claims.user_id, user_id=user_id, role=body.role
    )
    await record_audit(session, actor_id=claims.user_id, action='user.role', target_type='user', target_id=user_id, summary={'role': body.role})
    return row


@router.delete("/admin/users/{user_id}", response_model=UserOut)
async def delete_user(
    user_id: UUID,
    claims: AccessClaims = Depends(require_admin),
    auth: AuthService = Depends(get_auth_service),
    session: AsyncSession = Depends(get_session),
):
    """Xóa mềm tài khoản (Giám đốc chốt 13:26, Phần 2 §3.7):
    is_deleted=True + is_activated=False, từ tự tạo của user đó
    cũng xóa mềm, thu hồi hết refresh token. Không tự xóa mình,
    không xóa admin cuối. Không có xóa vật lý ở đây."""
    row = await auth.delete_user_by_admin(
        admin_id=claims.user_id, user_id=user_id
    )
    await record_audit(session, actor_id=claims.user_id, action='user.delete', target_type='user', target_id=user_id)
    return row


@router.patch("/admin/users/{user_id}/activated", response_model=UserOut)
async def set_user_activated(
    user_id: UUID,
    body: SetActivatedIn,
    claims: AccessClaims = Depends(require_admin),
    auth: AuthService = Depends(get_auth_service),
    session: AsyncSession = Depends(get_session),
):
    row = await auth.set_user_activated(
        admin_id=claims.user_id,
        user_id=user_id,
        is_activated=body.is_activated,
    )
    await record_audit(session, actor_id=claims.user_id, action='user.activated', target_type='user', target_id=user_id, summary={'is_activated': body.is_activated})
    return row
