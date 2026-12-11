import pytest

from app.avatar_r2 import check_quota, validate_webp
from app.config import Settings


def test_webp_magic_and_quota():
    validate_webp(b"RIFF" + b"1234" + b"WEBP" + b"data")
    with pytest.raises(ValueError):
        validate_webp(b"PNG")
    with pytest.raises(ValueError):
        check_quota(used_bytes=9, new_bytes=2, quota_bytes=10)
    assert Settings().r2_avatar_quota_bytes == 9 * 1024**3
