"""Lỗi nghiệp vụ của tầng service — Marubatsu (Phần 3 Business).

Router (Phần 5) sẽ map các lỗi này sang mã HTTP; service chỉ raise
lỗi nghiệp vụ, không biết gì về HTTP.
"""

from __future__ import annotations


class ServiceError(Exception):
    """Lỗi nghiệp vụ chung.

    ``reason`` là mã máy đọc được cho log chẩn đoán (vd lý do 401:
    ``expired_token``/``invalid_token``/``refresh_token_expired``);
    không hiện cho client, response vẫn {code, message} như cũ.
    """

    def __init__(self, message: str = "", *, reason: str | None = None):
        super().__init__(message)
        self.reason = reason


class NotFoundError(ServiceError):
    """Không tìm thấy dòng (hoặc dòng đã xóa/tắt nên coi như không có)."""


class ForbiddenError(ServiceError):
    """Không có quyền: không phải chủ sở hữu, hoặc không phải admin."""


class ValidationError(ServiceError):
    """Dữ liệu đầu vào sai (mức chấm, khoảng giá trị, định dạng...)."""


class EmailTakenError(ValidationError):
    """Email đã đăng ký — đăng ký trùng email (quyết của anh
    2026-12-10: hiện rõ lỗi để frontend hiện). Là con của
    ValidationError nên test/service cũ bắt ValidationError vẫn
    đúng; router map riêng sang code "email_taken" (422) để
    frontend phân biệt bằng code, không so chuỗi message."""


class UsernameTakenError(ValidationError):
    """Username đã có người dùng — đăng ký trùng username (Chủ tịch
    giao 11/12). Router map riêng sang code "username_taken" (422)
    để frontend hiện lỗi ở ô tên đăng nhập."""


class UsernameCooldownError(ValidationError):
    """Đổi username chưa đủ 1 ngày — code username_change_cooldown."""


class GradingRejectedError(ServiceError):
    """Chấm bị từ chối theo luật — vd chấm 50-50 cho từ đã từng thuộc (§3.4)."""


class AuthenticationError(ServiceError):
    """Xác thực thất bại: sai mật khẩu, token không hợp lệ/hết hạn."""


class AccountLockedError(ServiceError):
    """Tài khoản bị khóa (admin khóa) hoặc đăng nhập bị khóa tạm thời
    sau 5 lần sai liên tiếp (Đ14)."""


class ConflictError(ServiceError):
    """Xung đột nền dữ liệu/optimistic locking — HTTP 409."""






class GradeBeforeDueError(ConflictError):
    """Cham truoc han FSRS: 409 grade_before_due kem due_at."""

    def __init__(self, due_at):
        super().__init__(
            "Chưa đến hạn ôn — chưa chấm lại được.",
            reason="grade_before_due",
        )
        self.due_at = due_at


class GradeRollbackConflictError(ConflictError):
    """Rollback lech lan cham moi nhat (may khac da cham/rollback)."""

    def __init__(self, message="Từ này đã được chấm ở máy khác."):
        super().__init__(message, reason="grade_rollback_conflict")
class StepUpRequiredError(ForbiddenError):
    """Chưa/hết phiên quản lý 2FA — HTTP 403 step_up_required."""

    def __init__(self, message: str = "Cần xác thực hai lớp."):
        super().__init__(message, reason="step_up_required")


class RateLimitedError(ServiceError):
    """Vượt ngưỡng chống lạm dụng — HTTP 429."""
