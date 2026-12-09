"""Tầng Router — HTTP API (Phần 5).

Router chỉ dịch HTTP ↔ service: parse request, gọi service, trả
schema; không chứa luật nghiệp vụ. Lỗi business (ServiceError) được
map sang mã HTTP + thông báo tiếng Việt ở ``deps.
service_error_handler``.
"""

from . import auth, catalog, study, sync, words

__all__ = ["auth", "catalog", "study", "sync", "words"]
