"""Avatar R2: kiểm WebP, giới hạn dung lượng, xóa ảnh cũ."""

from __future__ import annotations

MAX_AVATAR_BYTES = 2 * 1024 * 1024


def validate_webp(data: bytes) -> None:
    if len(data) > MAX_AVATAR_BYTES:
        raise ValueError("Ảnh avatar quá lớn.")
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError("Ảnh avatar phải là WebP.")


def check_quota(*, used_bytes: int, new_bytes: int, quota_bytes: int) -> None:
    if used_bytes + new_bytes > quota_bytes:
        raise ValueError("Kho avatar đã đầy.")


def avatar_key(user_id, version: int) -> str:
    return f"avatars/{user_id}/{version}.webp"


def old_avatar_keys(user_id, current_version: int) -> list[str]:
    """Khóa avatar cũ của chính user để xóa an toàn sau khi đổi."""
    return [
        avatar_key(user_id, version)
        for version in range(1, current_version)
    ]


def is_own_avatar_key(user_id, key: str) -> bool:
    return key.startswith(f"avatars/{user_id}/") and key.endswith(
        ".webp"
    )
