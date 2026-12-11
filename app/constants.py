"""Hằng số dùng chung — mã lỗi API chuẩn hóa (Giám đốc giao 11/12).

Mọi response lỗi dùng {"code": ErrorCode, "message": tiếng Việt},
không dùng trường detail và không lộ chi tiết nội bộ.
"""

from enum import StrEnum


class ErrorCode(StrEnum):
    NOT_FOUND = "not_found"
    FORBIDDEN = "forbidden"
    VALIDATION_ERROR = "validation_error"
    EMAIL_TAKEN = "email_taken"
    USERNAME_TAKEN = "username_taken"
    USERNAME_CHANGE_COOLDOWN = "username_change_cooldown"
    GRADING_REJECTED = "grading_rejected"
    AUTHENTICATION_ERROR = "authentication_error"
    ACCOUNT_LOCKED = "account_locked"
    SERVICE_ERROR = "service_error"
    INTERNAL_ERROR = "internal_error"
    PAYLOAD_TOO_LARGE = "payload_too_large"
    REQUEST_TIMEOUT = "request_timeout"
    HEAVY_QUEUE_FULL = "heavy_queue_full"
    HEAVY_QUEUE_TIMEOUT = "heavy_queue_timeout"
