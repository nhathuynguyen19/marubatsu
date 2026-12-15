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
    RATE_LIMITED = "rate_limited"
    WORD_LINKED_READONLY = "word_linked_readonly"
    WORD_EMPTY = "word_empty"
    LESSON_NOT_FOUND = "lesson_not_found"
    WORD_ALREADY_DELETED = "word_already_deleted"
    WORD_NOT_FOUND = "word_not_found"
    WORD_DUPLICATE_KHO = "word_duplicate_kho"
    WORD_NOT_OWNER = "word_not_owner"
    CONFLICT = "conflict"
    GRADE_BEFORE_DUE = "grade_before_due"
    GRADE_ROLLBACK_CONFLICT = "grade_rollback_conflict"
    STEP_UP_REQUIRED = "step_up_required"
    CONFLICT = "conflict"


ERROR_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.NOT_FOUND: "Không tìm thấy.",
    ErrorCode.FORBIDDEN: "Không có quyền.",
    ErrorCode.VALIDATION_ERROR: "Dữ liệu không hợp lệ.",
    ErrorCode.EMAIL_TAKEN: "Email này đã được sử dụng.",
    ErrorCode.USERNAME_TAKEN: "Tên đăng nhập này đã được sử dụng.",
    ErrorCode.USERNAME_CHANGE_COOLDOWN: "Chưa đổi tên đăng nhập lại được.",
    ErrorCode.GRADING_REJECTED: "Không chấm được.",
    ErrorCode.AUTHENTICATION_ERROR: "Chưa đăng nhập.",
    ErrorCode.ACCOUNT_LOCKED: "Tài khoản đã bị khóa.",
    ErrorCode.SERVICE_ERROR: "Đã xảy ra lỗi — thử lại sau.",
    ErrorCode.INTERNAL_ERROR: "Đã xảy ra lỗi — thử lại sau.",
    ErrorCode.PAYLOAD_TOO_LARGE: "Dữ liệu gửi lên quá lớn.",
    ErrorCode.REQUEST_TIMEOUT: "Hệ thống đang bận, thử lại sau ít giây.",
    ErrorCode.HEAVY_QUEUE_FULL: "Hệ thống đang bận, thử lại sau ít giây.",
    ErrorCode.HEAVY_QUEUE_TIMEOUT: "Hệ thống đang bận, thử lại sau ít giây.",
    ErrorCode.RATE_LIMITED: "Hệ thống đang bận, thử lại sau ít giây.",
    ErrorCode.WORD_LINKED_READONLY: "Từ này chỉ đọc.",
    ErrorCode.WORD_EMPTY: "Từ trống.",
    ErrorCode.LESSON_NOT_FOUND: "Không có bài học này.",
    ErrorCode.WORD_ALREADY_DELETED: "Từ đã bị xóa.",
    ErrorCode.WORD_NOT_FOUND: "Không tìm thấy từ.",
    ErrorCode.WORD_DUPLICATE_KHO: "Từ đã có trong Kho.",
    ErrorCode.WORD_NOT_OWNER: "Không phải chủ sở hữu từ này.",
    ErrorCode.CONFLICT: "Dữ liệu đã thay đổi — tải lại rồi thử lại.",
    ErrorCode.GRADE_BEFORE_DUE: "Chưa đến hạn ôn — chưa chấm lại được.",
    ErrorCode.GRADE_ROLLBACK_CONFLICT: "Từ này đã được chấm ở máy khác — đã tải trạng thái mới nhất.",
    ErrorCode.STEP_UP_REQUIRED: "Cần xác thực hai lớp để vào quản lý.",
    ErrorCode.CONFLICT: "Dữ liệu đã thay đổi — tải lại rồi thử lại.",
}

# Reason nghiep vu duoc nang thanh code cho client (words service).
CLIENT_REASON_CODES: frozenset[str] = frozenset(
    {
        ErrorCode.WORD_LINKED_READONLY,
        ErrorCode.WORD_EMPTY,
        ErrorCode.LESSON_NOT_FOUND,
        ErrorCode.WORD_ALREADY_DELETED,
        ErrorCode.WORD_NOT_FOUND,
        ErrorCode.WORD_DUPLICATE_KHO,
        ErrorCode.WORD_NOT_OWNER,
        ErrorCode.CONFLICT,
        ErrorCode.GRADE_BEFORE_DUE,
        ErrorCode.GRADE_ROLLBACK_CONFLICT,
        ErrorCode.STEP_UP_REQUIRED,
        ErrorCode.CONFLICT,
    }
)

# Audit API spam đợt 4 (15/12/2026): trần tổng theo user chống
# phình DB — dùng thật xa dưới trần (Kho ~3.000 từ; scope học thật
# chỉ vài phạm vi study/grammar/writing). Xóa mềm custom vẫn tính
# quota vì dòng + tiến độ còn giữ DB; xóa hẳn mới giải phóng.
MAX_CUSTOM_WORDS_PER_USER = 5000
MAX_STUDY_STATE_SCOPES_PER_USER = 50
