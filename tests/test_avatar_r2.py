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


def test_delete_old_avatar_twice_safe():
    from app.avatar_r2 import is_own_avatar_key, old_avatar_keys

    assert old_avatar_keys("u1", 3) == [
        "avatars/u1/1.webp",
        "avatars/u1/2.webp",
    ]
    assert is_own_avatar_key("u1", "avatars/u1/1.webp")
    assert not is_own_avatar_key("u1", "avatars/u2/1.webp")
