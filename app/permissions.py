"""Permission nhỏ suy ra từ role chính duy nhất (Manager, 15/12/2026).

Một user một role ``user``/``manager``/``admin``; không bảng
permission tùy biến từng user giai đoạn đầu. Admin bao hàm
permission Manager cộng permission duyệt/cấp role/Admin-only.
"""

from __future__ import annotations

ROLES = ("user", "manager", "admin")
CONTENT_TYPES = ("vocabulary", "grammar", "foundation", "kanji")

_MANAGER_PERMISSIONS = frozenset(
    {
        *(f"content.{t}.draft.create" for t in CONTENT_TYPES),
        "content.draft.read_all_masked",
        "content.draft.edit_own",
        "content.draft.cancel_own",
        "content.draft.submit_own",
        "feedback.read_masked",
        "feedback.reply",
        "feedback.status.update",
        "announcement.draft.create",
        "announcement.draft.edit_own",
        "announcement.draft.preview",
    }
)

_ADMIN_PERMISSIONS = _MANAGER_PERMISSIONS | frozenset(
    {
        *(f"content.{t}.write_direct" for t in CONTENT_TYPES),
        "content.draft.review",
        "content.draft.approve",
        "content.draft.reject",
        "role.manager.grant",
        "role.manager.revoke",
        "admin.users",
        "admin.chatbot_prompt",
        "admin.audit",
        "admin.abuse",
        "admin.cache",
        "admin.feedback",
        "admin.content",
        "announcement.publish",
        "announcement.review",
        "announcement.hide",
        "announcement.restore",
        "announcement.discard",
        "announcement.edit_published",
        "announcement.deploy_draft.review",
    }
)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "user": frozenset(),
    "manager": _MANAGER_PERMISSIONS,
    "admin": _ADMIN_PERMISSIONS,
}


def permissions_for_role(role: str | None) -> frozenset[str]:
    return ROLE_PERMISSIONS.get(role or "", frozenset())


def has_permission(role: str | None, permission: str) -> bool:
    return permission in permissions_for_role(role)
