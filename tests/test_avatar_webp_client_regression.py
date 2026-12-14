"""Regression: avatar client chuyển WebP trước khi PUT lên R2.

Cây cũ marubatsu-avatar (85a2212) chuyển canvas -> WebP rồi PUT raw,
nhưng dev/main vẫn POST multipart file gốc PNG/JPG, tốn quota R2.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _src() -> str:
    return (ROOT / "frontend/src/content/profile/index.html").read_text(
        encoding="utf-8"
    )


def test_avatar_converts_to_webp_and_puts_raw():
    src = _src()
    assert "toBlob" in src and "'image/webp'" in src
    assert "method: 'PUT'" in src
    assert "'Content-Type': blob.type || file.type" in src
    assert "new FormData()" not in src


def test_auth_api_passes_blob_raw_not_json():
    # QA 14/12: api() JSON.stringify(Blob) -> "{}" lam PUT avatar rong.
    auth = (ROOT / "frontend/assets/auth.js").read_text(encoding="utf-8")
    assert "opts.body instanceof Blob" in auth
    assert "(isForm || isBlob) ? opts.body" in auth


def test_avatar_resize_cap_and_fallback_original():
    src = _src()
    assert "512" in src  # thu cạnh dài tối đa, avatar chỉ hiện 64px
    assert "upload(file)" in src  # canvas/lỗi decode -> file gốc
    assert "Đang tải ảnh lên…" in src
    assert "syncMeAvatar(url2)" in src
