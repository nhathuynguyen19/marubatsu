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


def r2_object_url(settings, key: str) -> str:
    """URL object R2; endpoint kèm tên bucket thì bỏ để không nối hai lần.

    Production từng đặt R2_ENDPOINT dạng
    https://<account>.r2.cloudflarestorage.com/marubatsu-avatars kèm
    R2_BUCKET=marubatsu-avatars, code cũ nối thành
    .../marubatsu-avatars/marubatsu-avatars/avatars/... và R2 trả 400.
    """
    endpoint = settings.r2_endpoint.rstrip("/")
    bucket = settings.r2_bucket.strip("/")
    suffix = f"/{bucket}"
    while bucket and endpoint.endswith(suffix):
        endpoint = endpoint[: -len(suffix)].rstrip("/")
    return f"{endpoint}/{bucket}/{key}"


async def r2_put(settings, key: str, data: bytes, content_type: str = "image/webp") -> None:
    """PUT object lên R2 bằng SigV4, không log khóa bí mật."""
    import hashlib
    import hmac
    from datetime import datetime, timezone
    from urllib.parse import urlparse

    import httpx

    url = r2_object_url(settings, key)
    parsed = urlparse(url)
    now = datetime.now(timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")
    payload_hash = hashlib.sha256(data).hexdigest()
    headers = {
        "host": parsed.netloc,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
        "content-type": content_type,
    }
    signed = ";".join(sorted(headers))
    canonical_headers = "".join(
        f"{k}:{headers[k]}\n" for k in sorted(headers)
    )
    canonical = "\n".join(
        [
            "PUT",
            parsed.path,
            "",
            canonical_headers,
            signed,
            payload_hash,
        ]
    )
    scope = f"{date_stamp}/auto/s3/aws4_request"
    to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            scope,
            hashlib.sha256(canonical.encode()).hexdigest(),
        ]
    )

    def _hmac(key_bytes, msg):
        return hmac.new(key_bytes, msg.encode(), hashlib.sha256).digest()

    k_date = _hmac(
        ("AWS4" + settings.r2_secret_access_key).encode(), date_stamp
    )
    k_region = _hmac(k_date, "auto")
    k_service = _hmac(k_region, "s3")
    k_signing = _hmac(k_service, "aws4_request")
    signature = hmac.new(
        k_signing, to_sign.encode(), hashlib.sha256
    ).hexdigest()
    headers["Authorization"] = (
        "AWS4-HMAC-SHA256 "
        f"Credential={settings.r2_access_key_id}/{scope}, "
        f"SignedHeaders={signed}, Signature={signature}"
    )
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.put(url, content=data, headers=headers)
    if response.status_code >= 300:
        raise RuntimeError(f"r2_status_{response.status_code}")


def detect_avatar(data: bytes) -> tuple[str, str]:
    """Nhận WebP/PNG/JPEG theo magic bytes, trả (đuôi, content-type)."""
    if len(data) > MAX_AVATAR_BYTES:
        raise ValueError("Ảnh avatar quá lớn.")
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp", "image/webp"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png", "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg", "image/jpeg"
    raise ValueError("Ảnh avatar phải là PNG, JPG hoặc WebP.")
