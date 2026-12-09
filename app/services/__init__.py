"""Tầng Service — Marubatsu (Phần 3 Business, Phần 5 triển khai).

Service chỉ phụ thuộc Protocol của repository (``app.repositories.
protocols``), KHÔNG phụ thuộc bản cài đặt Postgres — tiêm qua
FastAPI ``Depends`` với ``AsyncSession`` từ ``app.db.get_session``
(khi router được thêm ở Phần 5).

- ``CatalogService``: đọc nội dung Kho (chỉ đọc).
- ``GradingService``: lưu kết quả chấm — máy trạng thái §3.2, từ chối
  50-50 cho từ đã từng thuộc §3.4. FSRS tính ở trình duyệt (§1.1),
  server chỉ lưu số trình duyệt gửi.
- ``WordService``: từ tự tạo / liên kết / bầu cử / xóa — Đ4-a, Đ5,
  Đ16, Đ17, Đ18, Đ22, Đ23.
- ``StudyStateService``: vị trí đang học + tùy chọn (§4.6).
- ``SyncService``: đọc đồng bộ delta + toàn bộ (§1.1).
- ``AuthService``: đăng ký, xác minh email, đăng nhập, JWT, refresh,
  đăng xuất, quên mật khẩu, quản trị user (§7: Đ6–Đ9, Đ14, Đ15).

KHÔNG có ở đây: ImportService (pipeline cào/build ghi Kho), HTTP
routers (Phần 5), tính FSRS phía server (§1.1 cấm).
"""

from .auth import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    EMAIL_VERIFY_EXPIRE_HOURS,
    LOGIN_LOCK_MINUTES,
    MAX_FAILED_LOGINS,
    MIN_PASSWORD_LENGTH,
    PASSWORD_RESET_EXPIRE_HOURS,
    REFRESH_TOKEN_EXPIRE_DAYS,
    AccessClaims,
    AccountLockedError,
    AuthenticationError,
    AuthService,
    BrevoMailer,
    DefaultAuthService,
    DevMailer,
    LoginAttemptTracker,
    LoginResult,
    Mailer,
    RegisterResult,
    SentMail,
    create_access_token,
    create_email_verification_token,
)
from .catalog import CatalogService, DefaultCatalogService
from .common import GRADES, Grade, MasteryLevel, ServiceBase, atomic
from .errors import (
    ForbiddenError,
    GradingRejectedError,
    NotFoundError,
    ServiceError,
    ValidationError,
)
from .grading import DefaultGradingService, GradingService
from .study_state import DefaultStudyStateService, StudyStateService
from .sync import DefaultSyncService, Delta, FullCatalog, SyncService
from .words import (
    CustomDuplicateChoice,
    CustomWordDuplicateInfo,
    CustomWordResult,
    DefaultWordService,
    ElectionResult,
    KhoSameLessonAdminChoice,
    MeaningChoice,
    WordService,
    course_order_key,
)

__all__ = [
    "ACCESS_TOKEN_EXPIRE_MINUTES",
    "AccessClaims",
    "AccountLockedError",
    "AuthenticationError",
    "AuthService",
    "BrevoMailer",
    "CatalogService",
    "CustomDuplicateChoice",
    "CustomWordDuplicateInfo",
    "CustomWordResult",
    "DefaultAuthService",
    "DefaultCatalogService",
    "DefaultGradingService",
    "DefaultStudyStateService",
    "DefaultSyncService",
    "DefaultWordService",
    "Delta",
    "DevMailer",
    "EMAIL_VERIFY_EXPIRE_HOURS",
    "ElectionResult",
    "ForbiddenError",
    "FullCatalog",
    "GRADES",
    "Grade",
    "GradingRejectedError",
    "GradingService",
    "KhoSameLessonAdminChoice",
    "LOGIN_LOCK_MINUTES",
    "LoginAttemptTracker",
    "LoginResult",
    "MAX_FAILED_LOGINS",
    "MIN_PASSWORD_LENGTH",
    "Mailer",
    "MasteryLevel",
    "MeaningChoice",
    "NotFoundError",
    "PASSWORD_RESET_EXPIRE_HOURS",
    "REFRESH_TOKEN_EXPIRE_DAYS",
    "RegisterResult",
    "SentMail",
    "ServiceBase",
    "ServiceError",
    "StudyStateService",
    "SyncService",
    "ValidationError",
    "WordService",
    "atomic",
    "course_order_key",
    "create_access_token",
    "create_email_verification_token",
]
