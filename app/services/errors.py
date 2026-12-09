"""Lỗi nghiệp vụ của tầng service — Marubatsu (Phần 3 Business).

Router (Phần 5) sẽ map các lỗi này sang mã HTTP; service chỉ raise
lỗi nghiệp vụ, không biết gì về HTTP.
"""

from __future__ import annotations


class ServiceError(Exception):
    """Lỗi nghiệp vụ chung."""


class NotFoundError(ServiceError):
    """Không tìm thấy dòng (hoặc dòng đã xóa/tắt nên coi như không có)."""


class ForbiddenError(ServiceError):
    """Không có quyền: không phải chủ sở hữu, hoặc không phải admin."""


class ValidationError(ServiceError):
    """Dữ liệu đầu vào sai (mức chấm, khoảng giá trị, định dạng...)."""


class GradingRejectedError(ServiceError):
    """Chấm bị từ chối theo luật — vd chấm 50-50 cho từ đã từng thuộc (§3.4)."""


class AuthenticationError(ServiceError):
    """Xác thực thất bại: sai mật khẩu, token không hợp lệ/hết hạn."""


class AccountLockedError(ServiceError):
    """Tài khoản bị khóa (admin khóa) hoặc đăng nhập bị khóa tạm thời
    sau 5 lần sai liên tiếp (Đ14)."""
