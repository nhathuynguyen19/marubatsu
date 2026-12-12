"""Avatar R2: kiểm WebP, giới hạn dung lượng, xóa ảnh cũ."""

from __future__ import annotations

MAX_AVATAR_BYTES = 2 * 1024 * 1024


def _clean_env(value) -> str:
    """Bỏ khoảng trắng thừa quanh giá trị env R2 trước khi dùng/ký."""
    return str(value or "").strip()


class R2Error(RuntimeError):
    """Lỗi R2 đã lọc: chỉ status + mã XML Code/Message, không secret."""

    def __init__(self, status_code: int, xml_code: str = "", message: str = ""):
        self.status_code = status_code
        self.xml_code = xml_code
        self.r2_message = message
        self.code = f"r2_status_{status_code}" + (
            f":{xml_code}" if xml_code else ""
        )
        super().__init__(self.code)


def parse_r2_error(body) -> tuple[str, str]:
    """Trích <Code>/<Message> từ XML lỗi S3/R2, đã lọc an toàn để log.

    Chỉ giữ ký tự an toàn cho Code, Message cắt 200 ký tự và bỏ
    ký tự điều khiển/xuống dòng. Body hỏng/không phải XML -> rỗng.
    """
    import re
    import xml.etree.ElementTree as ET

    if not body:
        return "", ""
    if isinstance(body, bytes):
        body = body[:8192].decode("utf-8", "replace")
    else:
        body = str(body)[:8192]
    code = message = ""
    try:
        root = ET.fromstring(body)
        for elem in root.iter():
            tag = elem.tag.rsplit("}", 1)[-1]
            if tag == "Code" and elem.text:
                code = elem.text.strip()
            elif tag == "Message" and elem.text:
                message = elem.text.strip()
    except ET.ParseError:
        m = re.search(r"<Code>([^<]{1,80})</Code>", body)
        if m:
            code = m.group(1).strip()
        m = re.search(r"<Message>([^<]{1,300})</Message>", body)
        if m:
            message = m.group(1).strip()
    code = re.sub(r"[^A-Za-z0-9_.-]", "", code)[:80]
    message = re.sub(r"[\x00-\x1f\x7f]+", " ", message)
    message = " ".join(message.split())[:200]
    return code, message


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
    endpoint = _clean_env(settings.r2_endpoint).rstrip("/")
    bucket = _clean_env(settings.r2_bucket).strip("/")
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
        ("AWS4" + _clean_env(settings.r2_secret_access_key)).encode(), date_stamp
    )
    k_region = _hmac(k_date, "auto")
    k_service = _hmac(k_region, "s3")
    k_signing = _hmac(k_service, "aws4_request")
    signature = hmac.new(
        k_signing, to_sign.encode(), hashlib.sha256
    ).hexdigest()
    headers["Authorization"] = (
        "AWS4-HMAC-SHA256 "
        f"Credential={_clean_env(settings.r2_access_key_id)}/{scope}, "
        f"SignedHeaders={signed}, Signature={signature}"
    )
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.put(url, content=data, headers=headers)
    if response.status_code >= 300:
        xml_code, message = parse_r2_error(
            getattr(response, "content", b"") or getattr(response, "text", "")
        )
        # Phòng thủ: không để khóa bí mật lọt vào log qua Message.
        for secret in (
            _clean_env(settings.r2_secret_access_key),
            _clean_env(settings.r2_access_key_id),
        ):
            if secret and secret in message:
                message = message.replace(secret, "[redacted]")
        raise R2Error(response.status_code, xml_code, message)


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
