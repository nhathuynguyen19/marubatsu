"""Avatar R2: kiểm WebP, giới hạn dung lượng, xóa ảnh cũ (DPIA 14/12).

Mọi object của một user nằm dưới prefix ``avatars/<user_id>/``;
đổi/xóa avatar và xóa tài khoản đều xóa object thật trên R2
(không chỉ gỡ ``avatar_url``) để ảnh không còn truy cập được qua
bucket công khai sau khi người dùng đã xóa.
"""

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


def avatar_prefix(user_id) -> str:
    return f"avatars/{user_id}/"


def is_own_avatar_key(user_id, key: str) -> bool:
    return key.startswith(avatar_prefix(user_id)) and key.endswith(
        (".webp", ".png", ".jpg")
    )


def avatar_key_from_url(user_id, url) -> str | None:
    """Trích khóa R2 của chính user từ avatar_url; URL lạ -> None."""
    if not url:
        return None
    marker = avatar_prefix(user_id)
    idx = str(url).find(marker)
    if idx < 0:
        return None
    key = str(url)[idx:].split("?", 1)[0].split("#", 1)[0]
    return key if is_own_avatar_key(user_id, key) else None


def r2_configured(settings) -> bool:
    return bool(
        _clean_env(getattr(settings, "r2_endpoint", ""))
        and _clean_env(getattr(settings, "r2_bucket", ""))
        and _clean_env(getattr(settings, "r2_access_key_id", ""))
        and _clean_env(getattr(settings, "r2_secret_access_key", ""))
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


def _signed_headers(settings, method: str, url: str, payload_hash: str,
                    content_type: str | None = None) -> dict:
    """Ký SigV4 cho PUT/DELETE/GET (kể cả query string), không log secret."""
    import hashlib
    import hmac
    from datetime import datetime, timezone
    from urllib.parse import parse_qsl, quote, urlparse

    parsed = urlparse(url)
    now = datetime.now(timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")
    headers = {
        "host": parsed.netloc,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
    }
    if content_type:
        headers["content-type"] = content_type
    signed = ";".join(sorted(headers))
    canonical_headers = "".join(
        f"{k}:{headers[k]}\n" for k in sorted(headers)
    )
    canonical_query = "&".join(
        f"{quote(k, safe='')}={quote(v, safe='')}"
        for k, v in sorted(parse_qsl(parsed.query, keep_blank_values=True))
    )
    canonical = "\n".join(
        [method, parsed.path, canonical_query, canonical_headers,
         signed, payload_hash]
    )
    scope = f"{date_stamp}/auto/s3/aws4_request"
    to_sign = "\n".join(
        ["AWS4-HMAC-SHA256", amz_date, scope,
         hashlib.sha256(canonical.encode()).hexdigest()]
    )

    def _hmac(key_bytes, msg):
        return hmac.new(key_bytes, msg.encode(), hashlib.sha256).digest()

    k_date = _hmac(
        ("AWS4" + _clean_env(settings.r2_secret_access_key)).encode(),
        date_stamp,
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
    return headers


def _raise_r2(settings, response) -> None:
    xml_code, message = parse_r2_error(
        getattr(response, "content", b"") or getattr(response, "text", "")
    )
    for secret in (
        _clean_env(settings.r2_secret_access_key),
        _clean_env(settings.r2_access_key_id),
    ):
        if secret and secret in message:
            message = message.replace(secret, "[redacted]")
    raise R2Error(response.status_code, xml_code, message)


async def _r2_request(settings, method: str, url: str,
                      data: bytes = b"",
                      content_type: str | None = None):
    import hashlib

    import httpx

    headers = _signed_headers(
        settings, method, url, hashlib.sha256(data).hexdigest(),
        content_type,
    )
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.request(
            method, url, content=data or None, headers=headers
        )
    if response.status_code >= 300:
        _raise_r2(settings, response)
    return response


async def r2_put(settings, key: str, data: bytes, content_type: str = "image/webp") -> None:
    """PUT object lên R2 bằng SigV4, không log khóa bí mật."""
    await _r2_request(
        settings, "PUT", r2_object_url(settings, key), data, content_type
    )


async def r2_delete(settings, key: str) -> None:
    """DELETE object trên R2; object không còn tồn tại vẫn coi như xong
    (S3/R2 trả 204 cho khóa không có) — idempotent khi gửi lại."""
    await _r2_request(settings, "DELETE", r2_object_url(settings, key))


async def r2_list_keys(settings, prefix: str) -> list[str]:
    """Liệt kê khóa dưới prefix (ListObjectsV2, theo trang)."""
    import xml.etree.ElementTree as ET
    from urllib.parse import quote

    keys: list[str] = []
    token = ""
    while True:
        query = f"list-type=2&prefix={quote(prefix, safe='')}"
        if token:
            query += f"&continuation-token={quote(token, safe='')}"
        url = f"{r2_object_url(settings, '')}?{query}"
        response = await _r2_request(settings, "GET", url)
        root = ET.fromstring(response.content)
        truncated = False
        token = ""
        for elem in root.iter():
            tag = elem.tag.rsplit("}", 1)[-1]
            if tag == "Key" and elem.text:
                keys.append(elem.text)
            elif tag == "IsTruncated":
                truncated = (elem.text or "").strip().lower() == "true"
            elif tag == "NextContinuationToken" and elem.text:
                token = elem.text
        if not truncated or not token:
            return keys


async def delete_user_avatar_objects(settings, user_id,
                                     avatar_url=None,
                                     keep_key=None) -> int:
    """Xóa MỌI object avatar của user trên R2, trả số khóa đã xóa.

    Liệt kê theo prefix của chính user (bắt cả object sót từ lần
    xóa/đổi avatar trước đây khi avatar_url đã gỡ); khóa trích từ
    avatar_url hiện tại luôn nằm trong danh sách xóa. Chỉ xóa khóa
    thuộc prefix của user — không bao giờ chạm object người khác.
    R2 chưa cấu hình -> 0 (không có kho thì không có object).
    Lỗi R2 ném R2Error để caller quyết định chặn hay ghi log.
    """
    if not r2_configured(settings):
        return 0
    keys = {
        k for k in await r2_list_keys(settings, avatar_prefix(user_id))
        if is_own_avatar_key(user_id, k)
    }
    current = avatar_key_from_url(user_id, avatar_url)
    if current:
        keys.add(current)
    keys.discard(keep_key)
    for key in sorted(keys):
        await r2_delete(settings, key)
    return len(keys)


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
