"""Dependencies cho routers — tiêm service thật (Postgres) + auth.

- Service được dựng từ ``AsyncSession`` theo request (``app.db``).
- Mailer + ``LoginAttemptTracker`` dùng chung một instance trong
  tiến trình (``SmtpMailer`` Gmail SMTP khi đã đặt SMTP_USER +
  SMTP_PASSWORD, không thì ``DevMailer`` ghi log — xem
  ``app.services.auth``; KHÔNG đổi router khi đổi mailer).
- Lỗi nghiệp vụ (``ServiceError``) được map sang mã HTTP + thông
  báo tiếng Việt ở ``service_error_handler`` (đăng ký trong
  ``app.main``).
"""

from __future__ import annotations

import logging

from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import JSONResponse

from app.audit_context import set_actor as _set_audit_actor
from app.captcha import AltchaCaptcha, derive_captcha_key
from app.config import settings
from app.constants import CLIENT_REASON_CODES, ERROR_MESSAGES, ErrorCode
from app.db import AsyncSessionLocal, get_session
from app.models import User
from app.repositories.postgres import (
    PostgresCourseRepository,
    PostgresCustomWordRepository,
    PostgresFeedbackRepository,
    PostgresGrammarFoundationRepository,
    PostgresGrammarPointRepository,
    PostgresKanjiRepository,
    PostgresGradeHistoryRepository,
    PostgresLearningProgressRepository,
    PostgresLessonRepository,
    PostgresRefreshTokenRepository,
    PostgresUserConsentRepository,
    PostgresUserRepository,
    PostgresUserStudyStateRepository,
    PostgresWordCharacterRepository,
    PostgresWordKanjiRepository,
    PostgresWordOccurrenceRepository,
    PostgresWordRepository,
    PostgresWrittenCharacterRepository,
)
from app.services.auth import (
    AccessClaims,
    AuthService,
    DefaultAuthService,
    DevMailer,
    LoginAttemptTracker,
    PasswordResetCooldown,
    SmtpMailer,
)
from app.services.catalog import CatalogService, DefaultCatalogService
from app.services.catalog_cache import CatalogCache
from app.services.errors import (
    AccountLockedError,
    ConflictError,
    RateLimitedError,
    StepUpRequiredError,
    AuthenticationError,
    EmailTakenError,
    UsernameCooldownError,
    UsernameTakenError,
    ForbiddenError,
    GradingRejectedError,
    NotFoundError,
    RateLimitedError,
    ServiceError,
    ValidationError,
)
from app.services import user_cache
from app.services.feedback import (
    DefaultFeedbackService,
    FeedbackService,
)
from app.services.grading import DefaultGradingService, GradingService
from app.services.ranking import RankingRecorder
from app.services.study_state import (
    DefaultStudyStateService,
    StudyStateService,
)
from app.services.sync import DefaultSyncService, SyncService
from app.services.words import DefaultWordService, WordService

# Mailer dùng chung tiến trình + bộ đếm đăng nhập sai.
# SmtpMailer (Gmail SMTP) khi đã đặt đủ SMTP_USER + SMTP_PASSWORD
# trong .env; không thì DevMailer (ghi log) — xem app.services.auth.
# Link xác minh tro về API (app_base_url, GET /auth/verify-email),
# link reset tro về trang web (frontend_base_url, /reset-password).
_log = logging.getLogger("marubatsu.mailer")


def _build_mailer():
    if settings.smtp_user and settings.smtp_password:
        # Canh bao khoi dong (chi log, khong doi hanh vi): mail that se
        # gui link xac minh/reset dung base URL dang cau hinh. Neu van
        # la localhost mac dinh thi link trong mail gui cho user se loi
        # (localhost khong mo duoc tu may user) — phai dat APP_BASE_URL /
        # FRONTEND_BASE_URL dung domain deploy (Koyeb) trong bien moi
        # truong. Vu 11/12: link reset gui di la marubatsu.koyeb.app
        # (domain cu da chet) vi bien moi truong tren Koyeb dat sai —
        # code khong the biet domain nao la dung, nen chi canh bao duoc
        # truong hop quen dat (con localhost); dat sai domain thi phai
        # sua bien moi truong tren Koyeb.
        for _name, _url in (
            ("APP_BASE_URL", settings.app_base_url),
            ("FRONTEND_BASE_URL", settings.frontend_base_url),
        ):
            if "localhost" in _url or "127.0.0.1" in _url:
                _log.warning(
                    "SmtpMailer se gui mail that nhung %s van la %s — "
                    "link xac minh/dat lai mat khau trong mail se loi; "
                    "dat %s dung domain deploy (Koyeb) trong bien moi truong.",
                    _name,
                    _url,
                    _name,
                )
        return SmtpMailer(
            host=settings.smtp_host,
            port=settings.smtp_port,
            user=settings.smtp_user,
            password=settings.smtp_password,
            base_url=settings.app_base_url,
            frontend_base_url=settings.frontend_base_url,
        )
    _log.warning(
        "SMTP_USER/SMTP_PASSWORD chua dat — dung DevMailer: mail KHONG "
        "gui that, link xac minh/reset (chua token) ghi vao log server. "
        "Tren production phai dat SMTP de tranh lo token qua log."
    )
    return DevMailer(
        base_url=settings.app_base_url,
        frontend_base_url=settings.frontend_base_url,
    )


_mailer = _build_mailer()
_attempts = LoginAttemptTracker()
_reset_cooldown = PasswordResetCooldown()
_resend_cooldown = PasswordResetCooldown()
_notice_cooldown = PasswordResetCooldown()
# CAPTCHA ALTCHA: khóa HMAC suy ra từ SECRET_KEY (không thêm biến mới).
_captcha = AltchaCaptcha(hmac_secret=derive_captcha_key(settings.secret_key))

# auto_error=False để tự log lý do 401 thiếu token (missing_token)
# trong get_current_claims; response giữ nguyên dạng FastAPI mặc
# định 401 {"detail": "Not authenticated"} + WWW-Authenticate.
oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/auth/login", auto_error=False
)

logger = logging.getLogger("app.auth")


# -- Map lỗi nghiệp vụ → HTTP --------------------------------------------


_ERROR_MAP: dict[type[ServiceError], tuple[int, str]] = {
    NotFoundError: (404, ErrorCode.NOT_FOUND),
    ForbiddenError: (403, ErrorCode.FORBIDDEN),
    ConflictError: (409, ErrorCode.CONFLICT),
    StepUpRequiredError: (403, ErrorCode.STEP_UP_REQUIRED),
    ConflictError: (409, ErrorCode.CONFLICT),
    RateLimitedError: (429, ErrorCode.SERVICE_ERROR),
    ValidationError: (422, ErrorCode.VALIDATION_ERROR),
    EmailTakenError: (422, ErrorCode.EMAIL_TAKEN),
    UsernameTakenError: (409, ErrorCode.USERNAME_TAKEN),
    UsernameCooldownError: (422, ErrorCode.USERNAME_CHANGE_COOLDOWN),
    GradingRejectedError: (422, ErrorCode.GRADING_REJECTED),
    AuthenticationError: (401, ErrorCode.AUTHENTICATION_ERROR),
    AccountLockedError: (423, ErrorCode.ACCOUNT_LOCKED),
    RateLimitedError: (429, ErrorCode.RATE_LIMITED),
    ServiceError: (400, ErrorCode.SERVICE_ERROR),
}


async def service_error_handler(request, exc: ServiceError):
    """Mọi lỗi business → {"code", "message" tiếng Việt}."""
    status, code = (400, ErrorCode.SERVICE_ERROR)
    for cls in type(exc).__mro__:
        if cls in _ERROR_MAP:
            status, code = _ERROR_MAP[cls]
            break
    if status in (401, 423):
        # Log lý do xác thực thất bại để chẩn đoán từ log server
        # (phân biệt thiếu/hết hạn/sai token, refresh chết, khóa
        # tài khoản) — chỉ method/path/reason, không token/email.
        logger.info(
            "auth_failed method=%s path=%s status=%s reason=%s",
            request.method,
            request.url.path,
            status,
            getattr(exc, "reason", None) or code,
        )
    reason = getattr(exc, "reason", None)
    if reason in CLIENT_REASON_CODES:
        code = ErrorCode(reason)
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    content = {"code": code, "message": str(exc)}
    due_at = getattr(exc, "due_at", None)
    if due_at is not None:
        content["due_at"] = due_at.isoformat()
    return JSONResponse(
        status_code=status, content=content, headers=headers,
    )


async def unhandled_error_handler(request, exc: Exception):
    """Lỗi không lường trước: trả chung chung, không lộ stack,
    SQL, đường dẫn file hay dữ liệu user khác (Bảo mật rà 11/12).
    Chi tiết chỉ vào log server theo loại lỗi."""
    logger.exception(
        "unhandled_error method=%s path=%s type=%s",
        request.method,
        request.url.path,
        type(exc).__name__,
    )
    return JSONResponse(
        status_code=500,
        content={
            "code": ErrorCode.INTERNAL_ERROR,
            "message": "Đã xảy ra lỗi — thử lại sau.",
        },
    )


async def http_error_handler(request, exc):
    """HTTPException thành code/message, không trường detail."""
    detail = exc.detail
    if isinstance(detail, dict) and "code" in detail:
        try:
            code = ErrorCode(detail["code"])
        except ValueError:
            code = ErrorCode.SERVICE_ERROR
        content = {
            "code": code,
            "message": ERROR_MESSAGES[code],
        }
    elif exc.status_code == 401:
        content = {
            "code": ErrorCode.AUTHENTICATION_ERROR,
            "message": "Chưa đăng nhập.",
        }
    elif exc.status_code == 404:
        content = {
            "code": ErrorCode.NOT_FOUND,
            "message": "Không tìm thấy.",
        }
    else:
        content = {
            "code": ErrorCode.SERVICE_ERROR,
            "message": "Đã xảy ra lỗi — thử lại sau.",
        }
    return JSONResponse(
        status_code=exc.status_code,
        content=content,
        headers=getattr(exc, "headers", None),
    )


async def validation_error_handler(request, exc):
    """422 bỏ input: không trả lại mật khẩu/token user đã nhập."""
    errors = [
        {
            "type": error.get("type"),
            "loc": error.get("loc"),
            "msg": error.get("msg"),
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={"code": ErrorCode.VALIDATION_ERROR, "errors": errors},
    )


# -- Service factories ----------------------------------------------------


def get_captcha_verifier() -> AltchaCaptcha:
    """Bộ kiểm tra CAPTCHA dùng chung tiến trình."""
    return _captcha


def get_user_repository(
    session: AsyncSession = Depends(get_session),
) -> PostgresUserRepository:
    return PostgresUserRepository(session)


def get_auth_service(
    session: AsyncSession = Depends(get_session),
) -> AuthService:
    return DefaultAuthService(
        session,
        users=PostgresUserRepository(session),
        custom_words=PostgresCustomWordRepository(session),
        progress=PostgresLearningProgressRepository(session),
        study_states=PostgresUserStudyStateRepository(session),
        refresh_tokens=PostgresRefreshTokenRepository(session),
        consents=PostgresUserConsentRepository(session),
        mailer=_mailer,
        secret_key=settings.secret_key,
        access_token_expire_minutes=settings.access_token_expire_minutes,
        refresh_token_expire_days=settings.refresh_token_expire_days,
        attempts=_attempts,
        reset_cooldown=_reset_cooldown,
        resend_cooldown=_resend_cooldown,
        notice_cooldown=_notice_cooldown,
    )


def get_catalog_service(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> CatalogService:
    return DefaultCatalogService(
        session,
        courses=PostgresCourseRepository(session),
        lessons=PostgresLessonRepository(session),
        words=PostgresWordRepository(session),
        occurrences=PostgresWordOccurrenceRepository(session),
        grammar_points=PostgresGrammarPointRepository(session),
        kanji=PostgresKanjiRepository(session),
        foundations=PostgresGrammarFoundationRepository(session),
        characters=PostgresWrittenCharacterRepository(session),
        word_characters=PostgresWordCharacterRepository(session),
        # Bước 2: RAM cache dữ liệu chung — service tự fallback về
        # DB khi cache chưa sẵn/lỗi (xem DefaultCatalogService).
        cache=request.app.state.catalog_cache,
    )


def get_catalog_cache(request: Request) -> CatalogCache:
    """RAM cache dữ liệu chung (bước 1 kế hoạch cache server) — đọc
    từ ``app.state``, không chạm DB; bước 2 các service đọc qua
    `get_catalog_service`/`get_sync_service` (dependency này giữ cho
    endpoint nào cần đọc cache trực tiếp)."""
    return request.app.state.catalog_cache


def get_word_service(
    session: AsyncSession = Depends(get_session),
) -> WordService:
    return DefaultWordService(
        session,
        words=PostgresWordRepository(session),
        occurrences=PostgresWordOccurrenceRepository(session),
        lessons=PostgresLessonRepository(session),
        courses=PostgresCourseRepository(session),
        custom_words=PostgresCustomWordRepository(session),
        progress=PostgresLearningProgressRepository(session),
        study_states=PostgresUserStudyStateRepository(session),
        word_characters=PostgresWordCharacterRepository(session),
        word_kanji=PostgresWordKanjiRepository(session),
    )


def get_grading_service(
    session: AsyncSession = Depends(get_session),
) -> GradingService:
    return DefaultGradingService(
        session,
        progress=PostgresLearningProgressRepository(session),
        words=PostgresWordRepository(session),
        custom_words=PostgresCustomWordRepository(session),
        ranking=RankingRecorder(session),
        grade_history=PostgresGradeHistoryRepository(session),
    )


def get_study_state_service(
    session: AsyncSession = Depends(get_session),
) -> StudyStateService:
    return DefaultStudyStateService(
        session,
        study_states=PostgresUserStudyStateRepository(session),
        courses=PostgresCourseRepository(session),
        lessons=PostgresLessonRepository(session),
    )


async def record_last_sync_background(user_id) -> None:
    """Ghi last_sync_at ở nền sau sync push, throttle 60 giây.

    Giám đốc Backend duyệt 11/12: không chặn phản hồi, chỉ ghi khi
    chưa có hoặc đã quá 60 giây. Lỗi chỉ log, không hỏng sync.
    """
    from datetime import datetime, timedelta, timezone

    try:
        now = datetime.now(timezone.utc)
        async with AsyncSessionLocal() as session:
            user = await PostgresUserRepository(session).get_by_id(
                user_id, include_inactive=True
            )
            if user is None:
                return
            if (
                user.last_sync_at is not None
                and user.last_sync_at > now - timedelta(seconds=60)
            ):
                return
            user.last_sync_at = now
            await session.commit()
    except Exception:
        logging.getLogger("app.sync").exception(
            "record_last_sync failed"
        )


def get_sync_service(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> SyncService:
    return DefaultSyncService(
        session,
        courses=PostgresCourseRepository(session),
        lessons=PostgresLessonRepository(session),
        words=PostgresWordRepository(session),
        occurrences=PostgresWordOccurrenceRepository(session),
        grammar_points=PostgresGrammarPointRepository(session),
        kanji=PostgresKanjiRepository(session),
        foundations=PostgresGrammarFoundationRepository(session),
        characters=PostgresWrittenCharacterRepository(session),
        custom_words=PostgresCustomWordRepository(session),
        progress=PostgresLearningProgressRepository(session),
        study_states=PostgresUserStudyStateRepository(session),
        word_characters=PostgresWordCharacterRepository(session),
        # Bước 2: RAM cache dữ liệu chung — service tự fallback về
        # DB khi cache chưa sẵn/lỗi (xem DefaultSyncService).
        cache=request.app.state.catalog_cache,
        # Hàng đợi chấm local: điểm ranking ghi lúc sync (PR #502).
        # Gắn nhầm sang get_catalog_service từng làm /catalog/* 500.
        ranking=RankingRecorder(session),
        grade_history=PostgresGradeHistoryRepository(session),
    )


# -- Auth: user hiện tại / admin ------------------------------------------


async def _require_token(
    request: Request,
    token: str | None = Depends(oauth2_scheme),
) -> str:
    """Thiếu Authorization: log reason=missing_token rồi trả 401
    đúng dạng FastAPI mặc định. Là dependency riêng đứng trước
    get_auth_service để thiếu token thì 401 ngay, không dựng
    service/session DB thừa (và không 500 khi cấu hình lỗi)."""
    if token is None:
        logger.info(
            "auth_failed method=%s path=%s status=401 "
            "reason=missing_token",
            request.method,
            request.url.path,
        )
        raise HTTPException(
            status_code=401,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return token


async def get_current_claims(
    token: str = Depends(_require_token),
    auth: AuthService = Depends(get_auth_service),
) -> AccessClaims:
    """Giải mã access JWT — sai/hết hạn thì 401 (AuthenticationError
    kèm reason expired_token/invalid_token, log ở
    service_error_handler)."""
    claims = auth.decode_access_token(token=token)
    _set_audit_actor(claims.user_id, claims.roles)
    return claims


async def get_optional_user_id(
    token: str | None = Depends(oauth2_scheme),
    auth: AuthService = Depends(get_auth_service),
) -> UUID | None:
    """Guest không token trả None, có token sai thì 401 như thường."""
    if token is None:
        return None
    claims = auth.decode_access_token(token=token)
    _set_audit_actor(claims.user_id, claims.roles)
    return claims.user_id


async def get_current_user(
    claims: AccessClaims = Depends(get_current_claims),
    session: AsyncSession = Depends(get_session),
) -> User:
    """User đang đăng nhập — cache snapshot TTL 30 giây (Giám đốc
    Backend duyệt 11/12), khóa/xóa/đổi role invalidate ngay ở
    service; hết TTL đọc lại DB để bắt tài khoản bị xóa/khóa sau
    khi token đã cấp. Không cache âm."""
    cached = user_cache.get(claims.user_id)
    if cached is not None:
        return cached
    user = await PostgresUserRepository(session).get_by_id(claims.user_id)
    if user is None:
        raise AuthenticationError(
            "Tài khoản không còn tồn tại.", reason="user_not_found"
        )
    if user.is_activated is False:
        raise AccountLockedError(
            "Tài khoản đã bị khóa — liên hệ quản trị viên.",
            reason=ErrorCode.ACCOUNT_LOCKED,
        )
    return user_cache.put(user)


async def get_current_user_fresh(
    claims: AccessClaims = Depends(get_current_claims),
    session: AsyncSession = Depends(get_session),
) -> User:
    """User đọc tươi từ DB: thu hồi/hạ role hiệu lực ngay cả khi
    JWT/cache còn role cũ (trích tối thiểu cho chatbot timeline
    phân quyền, release 16/12/2026)."""
    """User đọc tươi từ DB cho cổng quản lý: thu hồi/hạ role hiệu
    lực ngay cả khi JWT/cache còn role cũ (Manager 15/12/2026)."""
    user = await session.get(User, claims.user_id, populate_existing=True)
    if user is None or user.is_deleted:
        raise AuthenticationError(
            "Tài khoản không còn tồn tại.", reason="user_not_found"
        )
    if user.is_activated is False:
        raise AccountLockedError(
            "Tài khoản đã bị khóa — liên hệ quản trị viên.",
            reason=ErrorCode.ACCOUNT_LOCKED,
        )
    return user


def require_permission(permission: str, *, sensitive: bool = False):
    """Dependency factory: role DB hiện tại + permission nhỏ +
    phiên quản lý 2FA; sensitive cần step-up thật <=10 phút."""
    from app.permissions import has_permission
    from app.services.manager_security import (
        MANAGEMENT_COOKIE,
        ManagerSecurityService,
    )

    async def _gate(
        request: Request,
        user: User = Depends(get_current_user_fresh),
        session: AsyncSession = Depends(get_session),
    ) -> User:
        if not has_permission(user.role, permission):
            raise ForbiddenError(
                "Tài khoản không có quyền quản lý này."
            )
        await ManagerSecurityService(session).current_session(
            user, request.cookies.get(MANAGEMENT_COOKIE),
            sensitive=sensitive,
        )
        return user

    return _gate


async def require_admin(
    claims: AccessClaims = Depends(get_current_claims),
    user: User = Depends(get_current_user_fresh),
    request: Request = None,
    session: AsyncSession = Depends(get_session),
) -> AccessClaims:
    """Cổng Admin: role đọc từ DB (không tin JWT) + phiên quản lý
    2FA step-up. Manager/user bị 403; Admin chưa step-up nhận
    step_up_required và không nhận dữ liệu quản trị."""
    if user.role != "admin":
        raise ForbiddenError("Chỉ admin mới được làm việc này.")
    from app.services.manager_security import (
        MANAGEMENT_COOKIE,
        ManagerSecurityService,
    )

    raw = request.cookies.get(MANAGEMENT_COOKIE) if request else None
    if session is None or not raw:
        raise StepUpRequiredError()
    await ManagerSecurityService(session).current_session(user, raw)
    return claims


async def record_last_login_background(user_id, at) -> None:
    """Ghi last_login_at ở nền sau phản hồi login (Chủ tịch quyết
    11/12) — session riêng, lỗi chỉ log không ảnh hưởng login."""
    try:
        async with AsyncSessionLocal() as session:
            await get_auth_service(session).record_last_login(
                user_id=user_id, at=at
            )
    except Exception:
        logging.getLogger("app.auth").exception(
            "ghi last_login_at ở nền thất bại user_id=%s", user_id
        )


def get_feedback_service(
    session: AsyncSession = Depends(get_session),
) -> FeedbackService:
    return DefaultFeedbackService(
        session, feedbacks=PostgresFeedbackRepository(session)
    )
