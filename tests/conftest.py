"""Fixture dùng chung — reset bộ đếm rate limit trước mỗi test.

slowapi giữ bộ đếm theo IP trong bộ nhớ tiến trình, mọi TestClient đều
chung IP "testclient" nên test này mà không reset sẽ làm test khác
dính 429 oan. Reset ở đây để mỗi test bắt đầu với bộ đếm sạch.
"""

from __future__ import annotations

import pytest

from app.rate_limit import limiter


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture(autouse=True)
def _reset_hard_delete_tombstones():
    """Tombstone xóa hẳn sống trong RAM tiến trình (Q3) — test này
    ghi thì test khác sẽ thấy oan trong delta. Reset để mỗi test bắt
    đầu với tập trống (giống reset bộ đếm rate limit ở trên). Import
    lười trong fixture để khỏi kéo `app.services` lúc thu thập test
    (bài học 10/12: import ở cấp module có thể đóng băng cấu hình)."""
    from app.services.hard_delete_tombstones import clear_hard_deleted

    clear_hard_deleted()
    yield
    clear_hard_deleted()


def solve_captcha(client) -> str:
    """Lấy thử thách từ API rồi giải bằng thư viện altcha (như widget làm).

    Mỗi lần gọi lấy thử thách MỚI — thử thách đã giải không dùng lại
    được (server chống dùng lại theo salt).
    """
    from altcha import Challenge, Payload, derive_key_pbkdf2, solve_challenge

    r = client.get("/auth/captcha-challenge")
    assert r.status_code == 200, r.text
    challenge = Challenge.from_dict(r.json())
    solution = solve_challenge(challenge, derive_key=derive_key_pbkdf2)
    assert solution is not None
    return Payload(challenge, solution).to_base64()


def solve_captcha_v1(client) -> str:
    """Lấy thử thách v1 từ API rồi giải (như fallback SHA-256 thuần JS
    của frontend làm khi không có secure context).

    Mỗi lần gọi lấy thử thách MỚI — thử thách đã giải không dùng lại
    được (server chống dùng lại theo salt).
    """
    from altcha import PayloadV1, solve_challenge_v1

    r = client.get("/auth/captcha-challenge-v1")
    assert r.status_code == 200, r.text
    data = r.json()
    solution = solve_challenge_v1(
        data["challenge"], salt=data["salt"], max_number=data["maxNumber"]
    )
    assert solution is not None
    return PayloadV1(
        algorithm=data["algorithm"],
        challenge=data["challenge"],
        number=solution.number,
        salt=data["salt"],
        signature=data["signature"],
    ).to_base64()
